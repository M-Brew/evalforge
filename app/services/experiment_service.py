import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from opentelemetry.propagate import inject
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.adapters.target_config import HttpTarget
from app.core.config import settings
from app.core.exceptions import (
    ApplicationError,
    ConflictError,
    ValidationError,
)
from app.core.request_context import get_request_id
from app.evaluation import create_evaluation_engine
from app.evaluation.evaluators.base import BaseEvaluator
from app.evaluation.registry import EvaluatorRegistry
from app.experiments.evaluation_bridge import build_evaluation_input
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
    "validate_evaluator_requirements",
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


class ExperimentActiveError(ConflictError):
    """The experiment is queued or running."""

    code = "EXPERIMENT_ACTIVE"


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


def configured_evaluators(
    evaluators: list[dict[str, Any]],
    registry: EvaluatorRegistry,
) -> list[BaseEvaluator]:
    """
    The experiment's evaluators with their options applied.

    An unknown evaluator, or invalid options, is left out here and
    reported when the experiment runs, as before: only the
    dataset is checked at creation.
    """

    configured = []

    for item in evaluators:
        try:
            evaluator = registry.get(item["name"])
            configured.append(evaluator.configure(item.get("config")))

        except ValueError:
            continue

    return configured


def default_registry() -> EvaluatorRegistry:
    return create_evaluation_engine(
        judge_model=settings.judge_model,
        judge_api_key=settings.judge_api_key,
    ).registry


def validate_target_evaluators(
    target: HttpTarget | None,
    evaluators: list[dict[str, Any]],
    registry: EvaluatorRegistry | None = None,
) -> None:
    """
    An endpoint in retrieval mode returns no answer, so evaluators
    that look at the answer cannot be used with it.
    """

    if target is None or target.mode != "retrieval":
        return

    if registry is None:
        registry = default_registry()

    needing_output = [
        evaluator.name
        for evaluator in configured_evaluators(evaluators, registry)
        if evaluator.needs_output
    ]

    if needing_output:
        raise InvalidExperimentConfigurationError(
            f"{', '.join(needing_output)} evaluate(s) the answer, but "
            f"a target in retrieval mode returns none. Use "
            f"retrieval evaluators, or set the target's mode to "
            f"\"rag\"."
        )


def validate_evaluator_requirements(
    evaluators: list[dict[str, Any]],
    examples: Iterable[Any],
    registry: EvaluatorRegistry | None = None,
    *,
    passages_at_runtime: bool = False,
) -> None:
    """
    Check that every example has what each evaluator needs, such
    as reference_doc_ids for the retrieval evaluators or
    metadata.answerable for abstention.

    Without this, a dataset that does not suit an evaluator is only
    found out during the run, as an evaluator error on every
    example. `examples` yields objects with a DatasetExample's
    fields; `evaluators` is the experiment's evaluator list.

    With passages_at_runtime (an endpoint target), the passages
    come from the endpoint during the run, so they are not
    checked; labels such as reference_doc_ids still are.
    """

    if registry is None:
        registry = default_registry()

    configured = configured_evaluators(evaluators, registry)

    if not configured:
        return

    failures: dict[str, list[str]] = {}
    counts: dict[str, int] = {}

    for position, example in enumerate(examples, start=1):
        data = build_evaluation_input(
            dataset_input=example.input,
            generated_output="",
            reference_answer=example.reference_answer,
            reference_context=example.reference_context,
            reference_doc_ids=example.reference_doc_ids,
            metadata=example.metadata,
            # An empty list stands for "supplied by the endpoint":
            # evaluators accept it, and still check the labels.
            retrieved_contexts=[] if passages_at_runtime else None,
        )

        for evaluator in configured:
            try:
                evaluator.check_example(data)

            except ValueError as exc:
                counts[evaluator.name] = counts.get(evaluator.name, 0) + 1
                reported = failures.setdefault(evaluator.name, [])

                if len(reported) < MAX_REPORTED_TEMPLATE_ERRORS:
                    label = (
                        f"example '{example.external_id}'"
                        if example.external_id
                        else f"example {position}"
                    )
                    reported.append(f"{label}: {exc}")

    if not counts:
        return

    parts = []

    for name, count in counts.items():
        shown = failures[name]
        more = count - len(shown)
        suffix = f" ({more} more not shown)" if more else ""

        parts.append(
            f"{name} cannot evaluate {count} example(s){suffix}: "
            + " | ".join(shown)
        )

    raise InvalidExperimentConfigurationError(
        "The dataset version does not have what the evaluators "
        "need. " + " ; ".join(parts)
    )


def create_experiment(
    db: Session,
    *,
    project_id: UUID,
    dataset_version_id: UUID,
    name: str,
    model_provider: str | None,
    model_name: str | None,
    model_parameters: dict,
    prompt_template: str | None,
    evaluator_config: dict,
    owner_id: UUID,
    target: HttpTarget | None = None,
) -> Experiment:
    """
    Create a pending experiment: a model experiment (model and
    prompt template), or, with target, one that calls an
    application endpoint.
    """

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

    examples = db.execute(
        select(
            DatasetExample.external_id,
            DatasetExample.input,
            DatasetExample.reference_answer,
            DatasetExample.reference_context,
            DatasetExample.reference_doc_ids,
            DatasetExample.metadata_.label("metadata"),
        )
        .where(
            DatasetExample.dataset_version_id
            == dataset_version_id
        )
        .order_by(DatasetExample.created_at)
    ).all()

    evaluators = evaluator_config.get("evaluators", [])
    registry = default_registry()

    if target is None:
        validate_model_parameters(model_parameters)

        validate_prompt_template(
            prompt_template,
            (
                (example.external_id, example.input)
                for example in examples
            ),
        )

    validate_target_evaluators(target, evaluators, registry)

    validate_evaluator_requirements(
        evaluators,
        examples,
        registry,
        passages_at_runtime=target is not None,
    )

    experiment = Experiment(
        project_id=project_id,
        dataset_version_id=dataset_version_id,
        name=name,
        status="pending",
        target_type="model" if target is None else target.type,
        target_config=None if target is None else target.model_dump(),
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

    except IntegrityError as exc:
        # The dataset (or project) was deleted after the checks
        # above.
        db.rollback()
        raise DatasetVersionNotFoundError(
            "Dataset version does not exist in this project."
        ) from exc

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


def delete_experiment(
    db: Session,
    experiment_id: UUID,
    *,
    owner_id: UUID,
) -> None:
    """
    Delete an experiment with its results and evaluation results.

    Refused with ExperimentActiveError (409) while it is queued or
    running: a worker could be writing its results. Nothing else
    references an experiment (comparisons are computed on
    request), so any other status can be deleted.

    The experiment row is locked while this is decided. Scheduling
    moves an experiment out of "pending" with an UPDATE on the
    same row, so it cannot be queued between the check and the
    delete; a request to run it afterwards finds it gone.
    """

    try:
        experiment = get_owned_experiment(
            db,
            experiment_id,
            owner_id,
            for_update=True,
        )

        if experiment.status in ACTIVE_EXPERIMENT_STATUSES:
            raise ExperimentActiveError(
                f"The experiment is {experiment.status}. Wait for it "
                f"to finish before deleting it.",
                details={"status": experiment.status},
            )

        # ON DELETE CASCADE removes results and evaluation results.
        db.execute(
            delete(Experiment)
            .where(Experiment.id == experiment_id)
            .execution_options(synchronize_session=False)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    db.expunge_all()
