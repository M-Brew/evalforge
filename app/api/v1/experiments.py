from uuid import UUID

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DbSession
from app.models.entities import (
    EvaluationResult,
    ExperimentResult,
)
from app.schemas.experiments import (
    EvaluationResultRead,
    ExperimentCreate,
    ExperimentProgressRead,
    ExperimentRead,
    ExperimentResultDetailRead,
    ExperimentResultRead,
    ExperimentScheduleRead,
    ResultExampleRead,
)
from app.services.authorization import get_owned_result
from app.services.experiment_service import (
    create_experiment,
    delete_experiment,
    get_experiment,
    list_experiment_results_detailed,
    list_experiments,
    schedule_experiment,
)


# Service errors are ApplicationErrors, turned into responses by
# the handler in app.main. Every endpoint checks that the
# experiment's project belongs to the current user.
router = APIRouter(
    prefix="/experiments",
    tags=["Experiments"],
)


@router.post(
    "",
    response_model=ExperimentRead,
    status_code=201,
)
def create_experiment_endpoint(
    payload: ExperimentCreate,
    db: DbSession,
    user: CurrentUser,
):
    evaluator_config = {
        "evaluators": [
            item.model_dump()
            for item in payload.evaluators
        ]
    }

    return create_experiment(
        db,
        project_id=payload.project_id,
        dataset_version_id=payload.dataset_version_id,
        name=payload.name,
        model_provider=payload.model_provider,
        model_name=payload.model_name,
        model_parameters=payload.model_parameters,
        prompt_template=payload.prompt_template,
        evaluator_config=evaluator_config,
        owner_id=user.id,
        target=payload.target,
    )


@router.get(
    "",
    response_model=list[ExperimentRead],
)
def list_experiments_endpoint(
    project_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return list_experiments(
        db,
        project_id=project_id,
        owner_id=user.id,
    )


@router.get(
    "/{experiment_id}",
    response_model=ExperimentRead,
)
def get_experiment_endpoint(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return get_experiment(db, experiment_id, owner_id=user.id)


@router.delete(
    "/{experiment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_experiment_endpoint(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    """
    Delete an experiment with its results and evaluations.

    - 404 if it does not exist or belongs to another user.
    - 409 (EXPERIMENT_ACTIVE) while it is queued or running.
    """

    delete_experiment(db, experiment_id, owner_id=user.id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{experiment_id}/run",
    response_model=ExperimentScheduleRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def run_experiment(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    """
    Queue a pending experiment.

    The request only writes to PostgreSQL: the Celery task is
    published by the outbox dispatcher, so this succeeds even
    while the task queue is unavailable.

    - 404 if the experiment does not exist or is not the user's.
    - 409 if it is not pending (including a repeated request).
    - 429 if the project has too many active experiments.
    """

    scheduled = schedule_experiment(
        db,
        experiment_id,
        owner_id=user.id,
    )

    return ExperimentScheduleRead(
        experiment_id=scheduled.experiment_id,
        task_id=scheduled.task_id,
        status="queued",
        message="Experiment scheduled successfully.",
    )


@router.get(
    "/{experiment_id}/results",
    response_model=list[ExperimentResultRead],
)
def list_experiment_results_endpoint(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    get_experiment(db, experiment_id, owner_id=user.id)

    return list(
        db.scalars(
            select(ExperimentResult)
            .where(
                ExperimentResult.experiment_id == experiment_id
            )
            .order_by(ExperimentResult.created_at)
        ).all()
    )


@router.get(
    "/{experiment_id}/results/detailed",
    response_model=list[ExperimentResultDetailRead],
)
def list_experiment_results_detailed_endpoint(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    """
    Results with their dataset example and evaluation results,
    in dataset order. Evaluations follow the order of the
    experiment's evaluator configuration.
    """

    rows = list_experiment_results_detailed(
        db,
        experiment_id,
        owner_id=user.id,
    )

    return [
        ExperimentResultDetailRead(
            **ExperimentResultRead.model_validate(result).model_dump(),
            example=ResultExampleRead.model_validate(example),
            evaluations=[
                EvaluationResultRead.model_validate(evaluation)
                for evaluation in evaluations
            ],
        )
        for result, example, evaluations in rows
    ]


@router.get(
    "/results/{result_id}/evaluations",
    response_model=list[EvaluationResultRead],
)
def list_result_evaluations_endpoint(
    result_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    get_owned_result(db, result_id, user.id)

    return list(
        db.scalars(
            select(EvaluationResult)
            .where(
                EvaluationResult.experiment_result_id == result_id
            )
            .order_by(EvaluationResult.created_at)
        ).all()
    )


@router.get(
    "/{experiment_id}/progress",
    response_model=ExperimentProgressRead,
)
def get_experiment_progress(
    experiment_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return get_experiment(db, experiment_id, owner_id=user.id)
