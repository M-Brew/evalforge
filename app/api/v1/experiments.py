from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)
from sqlalchemy.orm import Session

from app.adapters.litellm_adapter import LiteLLMAdapter
from app.db.session import get_db
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.runner import (
    ExperimentExecutionError,
    ExperimentRunner,
)
from app.schemas.experiments import (
    ExperimentCreate,
    ExperimentRead,
    ExperimentResultRead,
    ExperimentRunRead,
    EvaluationResultRead,
)
from app.services.experiment_service import (
    DatasetVersionNotFoundError,
    ExperimentNotFoundError,
    InvalidExperimentConfigurationError,
    ProjectNotFoundError,
    create_experiment,
    get_experiment,
    list_experiments,
)

from sqlalchemy import select

from app.models.entities import (
    EvaluationResult,
    Experiment,
    ExperimentResult,
)

router = APIRouter(
    prefix="/experiments",
    tags=["Experiments"],
)

DbSession = Annotated[Session, Depends(get_db)]


def get_evaluation_bridge(
    request: Request,
) -> ExperimentEvaluationBridge:
    """
    The application must configure this dependency with
    the Lesson 3 evaluation engine.

    See the application wiring instructions below.
    """
    bridge = getattr(
        request.app.state,
        "evaluation_bridge",
        None,
    )

    if bridge is None:
        raise HTTPException(
            status_code=500,
            detail="Evaluation engine has not been configured.",
        )

    return bridge


@router.post(
    "",
    response_model=ExperimentRead,
    status_code=201,
)
def create_experiment_endpoint(
    payload: ExperimentCreate,
    db: DbSession,
):
    evaluator_config = {
        "evaluators": [
            item.model_dump()
            for item in payload.evaluators
        ]
    }

    try:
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
        )

    except ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except DatasetVersionNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except InvalidExperimentConfigurationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[ExperimentRead],
)
def list_experiments_endpoint(
    project_id: UUID,
    db: DbSession,
):
    return list_experiments(
        db,
        project_id=project_id,
    )


@router.get(
    "/{experiment_id}",
    response_model=ExperimentRead,
)
def get_experiment_endpoint(
    experiment_id: UUID,
    db: DbSession,
):
    try:
        return get_experiment(
            db,
            experiment_id,
        )

    except ExperimentNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


@router.post(
    "/{experiment_id}/run",
    response_model=ExperimentRunRead,
)
def run_experiment_endpoint(
    experiment_id: UUID,
    db: DbSession,
    evaluation_bridge: Annotated[
        ExperimentEvaluationBridge,
        Depends(get_evaluation_bridge),
    ],
):
    runner = ExperimentRunner(
        db=db,
        model_adapter=LiteLLMAdapter(),
        evaluation_bridge=evaluation_bridge,
    )

    try:
        return runner.run(experiment_id)

    except ExperimentExecutionError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


@router.get(
    "/{experiment_id}/results",
    response_model=list[ExperimentResultRead],
)
def list_experiment_results_endpoint(
    experiment_id: UUID,
    db: DbSession,
):
    experiment = db.get(
        Experiment,
        experiment_id,
    )

    if not experiment:
        raise HTTPException(
            status_code=404,
            detail="Experiment not found.",
        )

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
    "/results/{result_id}/evaluations",
    response_model=list[EvaluationResultRead],
)
def list_result_evaluations_endpoint(
    result_id: UUID,
    db: DbSession,
):
    result = db.get(
        ExperimentResult,
        result_id,
    )

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Experiment result not found.",
        )

    return list(
        db.scalars(
            select(EvaluationResult)
            .where(
                EvaluationResult.experiment_result_id == result_id
            )
            .order_by(EvaluationResult.created_at)
        ).all()
    )