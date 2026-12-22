from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DbSession
from app.schemas.comparisons import (
    ComparisonRequest,
    ExperimentComparisonRead,
)
from app.services.comparison_service import ComparisonService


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
    db: DbSession,
    user: CurrentUser,
):
    """
    Compare a candidate experiment with a baseline.

    - 404 if either experiment does not exist or is not the
      user's.
    - 422 if they cannot be compared (different projects or
      dataset versions, not completed, the same experiment).
    """

    service = ComparisonService(db, owner_id=user.id)

    return service.compare(
        baseline_experiment_id=request.baseline_experiment_id,
        candidate_experiment_id=request.candidate_experiment_id,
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
