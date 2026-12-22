from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Path,
    Query,
    Response,
    status,
)

from app.api.dependencies import CurrentUser, DbSession
from app.schemas.projects import (
    SLUG_MAX_LENGTH,
    ProjectCreate,
    ProjectRead,
    ProjectSummary,
    ProjectUpdate,
)
from app.services.project_service import (
    create_project,
    delete_project,
    get_project,
    get_project_by_slug,
    get_project_summary,
    list_projects,
    update_project,
)


# Service errors (not found, slug conflict, not empty...) are
# ApplicationErrors, turned into responses by the handler in
# app.main, so the endpoints do not map them one by one.
router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)

MAX_PAGE_SIZE = 100


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_project_endpoint(
    data: ProjectCreate,
    db: DbSession,
    user: CurrentUser,
):
    """
    Create a project owned by the current user. Without a slug,
    one is generated from the name ("Telecom Support" ->
    "telecom-support", or "telecom-support-2" if taken).
    """

    return create_project(db, data, owner_id=user.id)


@router.get(
    "",
    response_model=list[ProjectRead],
)
def list_projects_endpoint(
    response: Response,
    db: DbSession,
    user: CurrentUser,
    search: Annotated[
        str | None,
        Query(
            max_length=200,
            description="Case-insensitive match on name or slug.",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """
    The current user's projects, newest first. The total number
    of matching projects is returned in the ``X-Total-Count``
    header.
    """

    projects, total = list_projects(
        db,
        owner_id=user.id,
        search=search,
        limit=limit,
        offset=offset,
    )

    response.headers["X-Total-Count"] = str(total)

    return projects


# Declared before "/{project_id}" for readability; the paths
# cannot collide because "by-slug" is never a valid UUID.
@router.get(
    "/by-slug/{slug}",
    response_model=ProjectRead,
)
def get_project_by_slug_endpoint(
    slug: Annotated[str, Path(max_length=SLUG_MAX_LENGTH)],
    db: DbSession,
    user: CurrentUser,
):
    return get_project_by_slug(db, slug, owner_id=user.id)


@router.get(
    "/{project_id}",
    response_model=ProjectRead,
)
def get_project_endpoint(
    project_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    return get_project(db, project_id, owner_id=user.id)


@router.get(
    "/{project_id}/summary",
    response_model=ProjectSummary,
)
def get_project_summary_endpoint(
    project_id: UUID,
    db: DbSession,
    user: CurrentUser,
):
    """
    Counts of the project's datasets, versions, examples and
    experiments by status. Useful before deleting a project.
    """

    return get_project_summary(db, project_id, owner_id=user.id)


@router.patch(
    "/{project_id}",
    response_model=ProjectRead,
)
def update_project_endpoint(
    project_id: UUID,
    data: ProjectUpdate,
    db: DbSession,
    user: CurrentUser,
):
    """
    Change the fields sent. Renaming keeps the slug; send
    ``slug`` to change it.
    """

    return update_project(db, project_id, data, owner_id=user.id)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_project_endpoint(
    project_id: UUID,
    db: DbSession,
    user: CurrentUser,
    force: Annotated[
        bool,
        Query(
            description=(
                "Also delete the project's datasets, experiments "
                "and all their results."
            ),
        ),
    ] = False,
):
    """
    Delete a project.

    - 404 if it does not exist or belongs to another user.
    - 409 if it has queued or running experiments, even with
      ``force``.
    - 409 if it has datasets or experiments and ``force`` is
      not set.
    """

    delete_project(db, project_id, owner_id=user.id, force=force)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
