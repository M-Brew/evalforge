from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DbSession
from app.schemas.targets import TargetTestRead, TargetTestRequest
from app.services.target_service import try_target


router = APIRouter(
    prefix="/targets",
    tags=["Targets"],
)


@router.post(
    "/test",
    response_model=TargetTestRead,
)
def try_target_endpoint(
    payload: TargetTestRequest,
    db: DbSession,
    user: CurrentUser,
):
    """
    Call an endpoint target once with one example and return what
    an experiment would read from its response. A failed call is
    a 200 with ok false and the reason, not an error response.
    """

    return try_target(
        db,
        target=payload.target,
        project_id=payload.project_id,
        dataset_version_id=payload.dataset_version_id,
        example_id=payload.example_id,
        owner_id=user.id,
    )
