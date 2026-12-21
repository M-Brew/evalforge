from collections.abc import Iterable
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.experiments.prompt_renderer import (
    PromptRenderer,
    PromptRenderingError,
)
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
    Project,
)


MAX_REPORTED_TEMPLATE_ERRORS = 3


class ExperimentNotFoundError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


class DatasetVersionNotFoundError(Exception):
    pass


class InvalidExperimentConfigurationError(Exception):
    pass


def validate_prompt_template(
    prompt_template: str,
    examples: Iterable[tuple[str | None, dict[str, Any]]],
    renderer: PromptRenderer | None = None,
) -> None:
    """
    Check that the template renders for every example's input.

    Experiments run once, so a template that references a variable
    missing from some examples is rejected at creation rather than
    failing those examples during the run. Rendering each example
    uses the same code path as the run, so templates that guard
    optional variables (`{% if context is defined %}`) are accepted.

    `examples` yields (external_id, input) pairs.
    """

    renderer = renderer or PromptRenderer()

    failures: list[str] = []
    failed_count = 0

    for position, (external_id, example_input) in enumerate(
        examples,
        start=1,
    ):
        try:
            renderer.render(
                template=prompt_template,
                variables=example_input,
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
) -> Experiment:

    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if not project:
        raise ProjectNotFoundError(
            "Project does not exist."
        )

    dataset_version = db.scalar(
        select(DatasetVersion)
        .join(
            Dataset,
            DatasetVersion.dataset_id == Dataset.id,
        )
        .where(
            DatasetVersion.id == dataset_version_id,
            Dataset.project_id == project_id,
        )
    )

    if not dataset_version:
        raise DatasetVersionNotFoundError(
            "Dataset version does not exist in this project."
        )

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
) -> Experiment:

    experiment = db.scalar(
        select(Experiment).where(
            Experiment.id == experiment_id
        )
    )

    if not experiment:
        raise ExperimentNotFoundError(
            "Experiment not found."
        )

    return experiment


def list_experiments(
    db: Session,
    project_id: UUID,
) -> list[Experiment]:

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

    experiment = get_experiment(db, experiment_id)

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
