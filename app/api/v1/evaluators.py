from fastapi import APIRouter

from app.api.dependencies import CurrentUser
from app.schemas.evaluators import EvaluatorListRead
from app.services.evaluator_service import list_evaluators


router = APIRouter(
    prefix="/evaluators",
    tags=["Evaluators"],
)


@router.get(
    "",
    response_model=EvaluatorListRead,
)
def list_evaluators_endpoint(
    user: CurrentUser,
):
    """
    The evaluators an experiment can use, what each needs from the
    dataset, and the options it accepts.
    """

    return list_evaluators()
