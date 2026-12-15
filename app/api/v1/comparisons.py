from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db

from app.schemas.comparisons import (
    ComparisonRequest,
    ExperimentComparisonRead,
)

from app.services.comparison_service import (
    ComparisonService,
    ComparisonError,
)


router = APIRouter(
    prefix="/experiments/comparisons",
    tags=["Experiment Comparisons"],
)


@router.post(
    "",
    response_model=ExperimentComparisonRead,
)
def compare_experiments(
    request: ComparisonRequest,
    db: Session = Depends(get_db),
):
    service = ComparisonService(db)

    try:
        return service.compare(
            baseline_experiment_id=(
                request.baseline_experiment_id
            ),
            candidate_experiment_id=(
                request.candidate_experiment_id
            ),
            score_regression_threshold=(
                request.score_regression_threshold
            ),
            latency_regression_threshold_percentage=(
                request.latency_regression_threshold_percentage
            ),
            cost_regression_threshold_percentage=(
                request.cost_regression_threshold_percentage
            ),
        )

    except ComparisonError as exc:
        message = str(exc)

        if "not found" in message.lower():
            status_code = 404
        else:
            status_code = 422

        raise HTTPException(
            status_code=status_code,
            detail=message,
        )