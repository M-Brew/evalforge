import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from opentelemetry.propagate import inject
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.exceptions import (
    ApplicationError,
    ConflictError,
    ValidationError,
)
from app.core.request_context import get_request_id
from app.experiments.prompt_renderer import (
    PromptRenderer,
    PromptRenderingError,
)
from app.models.entities import (
    DatasetExample,
    EvaluationResult,
    Experiment,
    ExperimentResult,
    OutboxEvent,
    Project,
)
from app.observability.tracing import get_tracer
from app.outbox.dispatcher import EXECUTE_EXPERIMENT_EVENT
from app.services.authorization import (
    DatasetVersionNotFoundError,
    ExperimentNotFoundError,
    ProjectNotFoundError,
    get_owned_dataset_version,
    get_owned_experiment,
    get_owned_project,
)

__all__ = [
    "DatasetVersionNotFoundError",
    "ExperimentNotFoundError",
    "ProjectNotFoundError",
    "InvalidExperimentConfigurationError",
    "ExperimentNotPendingError",
    "ActiveExperimentLimitError",
    "EXECUTE_EXPERIMENT_EVENT",
    "create_experiment",
    "get_experiment",
    "list_experiments",
    "list_experiment_results_detailed",
    "schedule_experiment",
    "validate_model_parameters",
    "validate_prompt_template",
]

logger = logging.getLogger(__name__)

tracer = get_tracer(__name__)

MAX_REPORTED_TEMPLATE_ERRORS = 3

# Experiments a worker may be executing.
ACTIVE_EXPERIMENT_STATUSES = ("queued", "running")



class InvalidExperimentConfigurationError(ValidationError):
    code = "INVALID_EXPERIMENT_CONFIGURATION"


class ExperimentNotPendingError(ConflictError):
    code = "EXPERIMENT_NOT_PENDING"


class ActiveExperimentLimitError(ApplicationError):
    code = "ACTIVE_EXPERIMENT_LIMIT"
    status_code = 429


def validate_model_parameters(parameters: dict[str, Any]) -> None:
    """
    Reject limits above what the platform allows. The adapter
    also enforces them, so this only makes a bad configuration
    fail at creation rather than on every example.
    """

    def number(name: str) -> float | None:
        value = parameters.get(name)

        if value is None:
            return None

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidExperimentConfigurationError(
                f"model_parameters.{name} must be a number."
            )

        if value <= 0:
            raise InvalidExperimentConfigurationError(
                f"model_parameters.{name} must be greater than zero."
            )

        return value

    max_tokens = number("max_tokens")

    if (
        max_tokens is not None
        and max_tokens > settings.model_max_output_tokens
    ):
        raise InvalidExperimentConfigurationError(
            f"model_parameters.max_tokens cannot exceed "
            f"{settings.model_max_output_tokens}."
        )

    timeout = number("timeout")

    if (
        timeout is not None
        and timeout > settings.model_max_timeout_seconds
    ):
        raise InvalidExperimentConfigurationError(
            f"model_parameters.timeout cannot exceed "
            f"{settings.model_max_timeout_seconds:g} seconds."
        )


def validate_prompt_template(
    prompt_template: str,
    examples: Iterable[tuple[str | None, dict[str, Any]]],
    renderer: PromptRenderer | None = None,
    max_prompt_characters: int | None = None,
) -> None:
    """
    Check that the template renders for every example's input.

    Experiments run once, so a template that references a variable
    missing from some examples is rejected at creation rather than
    failing those examples during the run. Rendering each example
    uses the same code path as the run, so templates that guard
    optional variables (`{% if context is defined %}`) are accepted.

    `examples` yields (external_id, input) pairs. A rendered
    prompt longer than ``max_prompt_characters`` also fails.
    """

    renderer = renderer or PromptRenderer()

    if max_prompt_characters is None:
        max_prompt_characters = settings.max_prompt_characters

    failures: list[str] = []
    failed_count = 0

    for position, (external_id, example_input) in enumerate(
        examples,
        start=1,
    ):
        try:
            prompt = renderer.render(
                template=prompt_template,
                variables=example_input,
            )

            if len(prompt) > max_prompt_characters:
                raise PromptRenderingError(
                    f"rendered prompt has {len(prompt)} characters; "
                    f"the limit is {max_prompt_characters}"
                )

        except PromptRenderingError as exc:
            failed_count += 1

            if len(failures) < MAX_REPORTED_TEMPLATE_ERRORS:
                label = (
                    f"example '{external_id}'"
                    if external_id
                    else f"example {position}"
                )
                failures.append(f"{label}: {exc}")

    if failed_count:
        more = failed_count - len(failures)
        suffix = f" ({more} more not shown)" if more else ""

        raise InvalidExperimentConfigurationError(
            f"The prompt template cannot be rendered for "
            f"{failed_count} example(s) in the dataset version"
            f"{suffix}. "
            + " | ".join(failures)
        )


def create_experiment(
    db: Session,
    *,
    project_id: UUID,
    dataset_version_id: UUID,
    name: str,
    model_provider: str,
    model_name: str,
    model_parameters: dict,
    prompt_template: str,
    evaluator_config: dict,
    owner_id: UUID,
) -> Experiment:

    get_owned_project(db, project_id, owner_id)

    try:
        get_owned_dataset_version(
            db,
            dataset_version_id,
            owner_id,
            project_id=project_id,
        )
    except DatasetVersionNotFoundError as exc:
        raise DatasetVersionNotFoundError(
            "Dataset version does not exist in this project."
        ) from exc

    validate_model_parameters(model_parameters)

    validate_prompt_template(
        prompt_template,
        db.execute(
            select(
                DatasetExample.external_id,
                DatasetExample.input,
            )
            .where(
                DatasetExample.dataset_version_id
                == dataset_version_id
            )
            .order_by(DatasetExample.created_at)
        ).tuples(),
    )

    experiment = Experiment(
        project_id=project_id,
        dataset_version_id=dataset_version_id,
        name=name,
        status="pending",
        model_provider=model_provider,
        model_name=model_name,
        model_parameters=model_parameters,
        prompt_template=prompt_template,
        evaluator_config=evaluator_config,
    )

    try:
        db.add(experiment)
        db.commit()
        db.refresh(experiment)

        return experiment

    except Exception:
        db.rollback()
        raise


def get_experiment(
    db: Session,
    experiment_id: UUID,
    *,
    owner_id: UUID,
) -> Experiment:

    return get_owned_experiment(db, experiment_id, owner_id)


def list_experiments(
    db: Session,
    project_id: UUID,
    *,
    owner_id: UUID,
) -> list[Experiment]:

    get_owned_project(db, project_id, owner_id)

    return list(
        db.scalars(
            select(Experiment)
            .where(Experiment.project_id == project_id)
            .order_by(Experiment.created_at.desc())
        ).all()
    )


def list_experiment_results_detailed(
    db: Session,
    experiment_id: UUID,
    *,
    owner_id: UUID,
) -> list[tuple[ExperimentResult, DatasetExample, list[EvaluationResult]]]:
    """
    An experiment's results, each with its dataset example and
    evaluation results, in dataset order.

    Results are written in completion order, which varies between
    runs, so they are ordered by their example instead. Examples
    store no file position, and all examples from one import share
    a created_at (PostgreSQL's now() is the transaction start), so
    within an import they are ordered by external ID, then ID.
    Evaluations follow the order of the experiment's evaluator
    configuration and are loaded with one extra query rather than
    one per result.
    """

    experiment = get_experiment(db, experiment_id, owner_id=owner_id)

    configured = (experiment.evaluator_config or {}).get(
        "evaluators",
        [],
    )
    evaluator_order = {
        item.get("name"): position
        for position, item in enumerate(configured)
    }

    def evaluation_key(evaluation: EvaluationResult):
        return (
            evaluator_order.get(
                evaluation.evaluator_name,
                len(evaluator_order),
            ),
            evaluation.evaluator_name,
        )

    rows = db.execute(
        select(ExperimentResult, DatasetExample)
        .join(
            DatasetExample,
            ExperimentResult.dataset_example_id == DatasetExample.id,
        )
        .where(ExperimentResult.experiment_id == experiment_id)
        .options(selectinload(ExperimentResult.evaluations))
        .order_by(
            DatasetExample.created_at,
            DatasetExample.external_id.asc().nulls_last(),
            DatasetExample.id,
        )
    ).all()

    return [
        (
            result,
            example,
            sorted(result.evaluations, key=evaluation_key),
        )
        for result, example in rows
    ]


@dataclass(frozen=True)
class ScheduledExperiment:
    experiment_id: UUID
    task_id: str
    outbox_event_id: UUID


def schedule_experiment(
    db: Session,
    experiment_id: UUID,
    *,
    owner_id: UUID,
) -> ScheduledExperiment:
    """
    Queue a pending experiment for execution.

    The status change and an outbox event asking for the Celery
    task are committed in one transaction. The task is published
    later by the outbox dispatcher, so a broker outage cannot
    leave an experiment queued with no task: the event waits in
    PostgreSQL until the broker is back. Neither is committed if
    the transaction fails.

    The Celery task ID is chosen here and stored on the
    experiment, so a worker can verify it owns the experiment.

    Raises ExperimentNotFoundError (404), ExperimentNotPendingError
    (409) or ActiveExperimentLimitError (429).
    """

    experiment = get_owned_experiment(db, experiment_id, owner_id)

    try:
        # Serialises scheduling within the project, so two
        # requests cannot both pass the active-experiment limit.
        db.scalar(
            select(Project.id)
            .where(Project.id == experiment.project_id)
            .with_for_update()
        )

        active_count = db.scalar(
            select(func.count(Experiment.id)).where(
                Experiment.project_id == experiment.project_id,
                Experiment.status.in_(ACTIVE_EXPERIMENT_STATUSES),
            )
        ) or 0

        task_id = str(uuid4())

        # Atomic transition: of two concurrent requests, only one
        # can move the experiment out of "pending".
        claimed = db.execute(
            update(Experiment)
            .where(
                Experiment.id == experiment_id,
                Experiment.status == "pending",
            )
            .values(
                status="queued",
                celery_task_id=task_id,
            )
        )

        if claimed.rowcount != 1:
            raise ExperimentNotPendingError(
                "Only pending experiments can be scheduled."
            )

        if active_count >= settings.max_active_experiments_per_project:
            raise ActiveExperimentLimitError(
                f"This project already has {active_count} queued or "
                f"running experiment(s); the limit is "
                f"{settings.max_active_experiments_per_project}. "
                f"Wait for one to finish."
            )

        with tracer.start_as_current_span("experiment.schedule") as span:
            span.set_attribute("experiment.id", str(experiment_id))
            span.set_attribute("celery.task_id", task_id)

            # Captured inside the span so the worker's spans join
            # this request's trace, however late the task is
            # published.
            trace_context: dict[str, str] = {}
            inject(trace_context)

        event = OutboxEvent(
            event_type=EXECUTE_EXPERIMENT_EVENT,
            payload={
                "experiment_id": str(experiment_id),
                "task_id": task_id,
                "trace_context": trace_context,
                "request_id": get_request_id(),
            },
            status="pending",
        )

        db.add(event)
        db.commit()

    except Exception:
        db.rollback()
        raise

    logger.info(
        "Experiment scheduled",
        extra={
            "experiment_id": str(experiment_id),
            "celery_task_id": task_id,
            "outbox_event_id": str(event.id),
        },
    )

    return ScheduledExperiment(
        experiment_id=experiment_id,
        task_id=task_id,
        outbox_event_id=event.id,
    )
