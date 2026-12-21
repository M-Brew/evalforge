from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.projects import (
    SLUG_MAX_LENGTH,
    ProjectCreate,
    ProjectRead,
    ProjectSummary,
    ProjectUpdate,
)
from app.services.project_service import (
    ProjectHasActiveExperimentsError,
    ProjectNotEmptyError,
    ProjectNotFoundError,
    ProjectSlugConflictError,
    create_project,
    delete_project,
    get_project,
    get_project_by_slug,
    get_project_summary,
    list_projects,
    update_project,
)


router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)

DbSession = Annotated[Session, Depends(get_db)]

MAX_PAGE_SIZE = 100


def _not_found(exc: ProjectNotFoundError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=str(exc),
    )


def _conflict(exc: Exception) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    )


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_project_endpoint(
    data: ProjectCreate,
    db: DbSession,
):
    """
    Create a project. Without a slug, one is generated from the
    name ("Telecom Support" -> "telecom-support", or
    "telecom-support-2" if taken).
    """

    try:
        return create_project(db, data)

    except ProjectSlugConflictError as exc:
        raise _conflict(exc) from exc


@router.get(
    "",
    response_model=list[ProjectRead],
)
def list_projects_endpoint(
    response: Response,
    db: DbSession,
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
    Projects, newest first. The total number of matching
    projects is returned in the ``X-Total-Count`` header.
    """

    projects, total = list_projects(
        db,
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
):
    try:
        return get_project_by_slug(db, slug)

    except ProjectNotFoundError as exc:
        raise _not_found(exc) from exc


@router.get(
    "/{project_id}",
    response_model=ProjectRead,
)
def get_project_endpoint(
    project_id: UUID,
    db: DbSession,
):
    try:
        return get_project(db, project_id)

    except ProjectNotFoundError as exc:
        raise _not_found(exc) from exc


@router.get(
    "/{project_id}/summary",
    response_model=ProjectSummary,
)
def get_project_summary_endpoint(
    project_id: UUID,
    db: DbSession,
):
    """
    Counts of the project's datasets, versions, examples and
    experiments by status. Useful before deleting a project.
    """

    try:
        return get_project_summary(db, project_id)

    except ProjectNotFoundError as exc:
        raise _not_found(exc) from exc


@router.patch(
    "/{project_id}",
    response_model=ProjectRead,
)
def update_project_endpoint(
    project_id: UUID,
    data: ProjectUpdate,
    db: DbSession,
):
    """
    Change the fields sent. Renaming keeps the slug; send
    ``slug`` to change it.
    """

    try:
        return update_project(db, project_id, data)

    except ProjectNotFoundError as exc:
        raise _not_found(exc) from exc

    except ProjectSlugConflictError as exc:
        raise _conflict(exc) from exc


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_project_endpoint(
    project_id: UUID,
    db: DbSession,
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

    - 404 if it does not exist.
    - 409 if it has queued or running experiments, even with
      ``force``.
    - 409 if it has datasets or experiments and ``force`` is
      not set.
    """

    try:
        delete_project(db, project_id, force=force)

    except ProjectNotFoundError as exc:
        raise _not_found(exc) from exc

    except (
        ProjectHasActiveExperimentsError,
        ProjectNotEmptyError,
    ) as exc:
        raise _conflict(exc) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
