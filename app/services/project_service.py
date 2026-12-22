import re
import unicodedata
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.services.authorization import ProjectNotFoundError
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    Experiment,
    Project,
)
from app.schemas.projects import (
    SLUG_MAX_LENGTH,
    ProjectCreate,
    ProjectUpdate,
)


# Experiments a worker may be executing. Deleting their rows
# would break the worker mid-run, so a project with any of
# them cannot be deleted, even with force.
ACTIVE_EXPERIMENT_STATUSES = frozenset({"queued", "running"})

# Attempts to find a free generated slug when a concurrent
# request takes the same one first.
SLUG_GENERATION_ATTEMPTS = 3

DEFAULT_SLUG = "project"


class ProjectSlugConflictError(ConflictError):
    code = "PROJECT_SLUG_CONFLICT"


class ProjectNotEmptyError(ConflictError):
    """The project has data and the delete was not forced."""

    def __init__(self, *, dataset_count: int, experiment_count: int):
        self.dataset_count = dataset_count
        self.experiment_count = experiment_count

        super().__init__(
            f"Project contains {dataset_count} dataset(s) and "
            f"{experiment_count} experiment(s). Delete them first, "
            f"or delete with force=true to remove the project and "
            f"everything in it.",
            code="PROJECT_NOT_EMPTY",
            details={
                "dataset_count": dataset_count,
                "experiment_count": experiment_count,
            },
        )


class ProjectHasActiveExperimentsError(ConflictError):
    """The project has queued or running experiments."""

    def __init__(self, *, active_experiment_count: int):
        self.active_experiment_count = active_experiment_count

        super().__init__(
            f"Project has {active_experiment_count} queued or "
            f"running experiment(s). Wait for them to finish "
            f"before deleting the project.",
            code="PROJECT_HAS_ACTIVE_EXPERIMENTS",
            details={
                "active_experiment_count": active_experiment_count,
            },
        )


# --- Slugs -----------------------------------------------------------


def slugify(value: str, max_length: int = SLUG_MAX_LENGTH) -> str:
    """
    URL-safe slug: "Telecom Support (RAG)" -> "telecom-support-rag".

    Accents are reduced to ASCII ("Café" -> "cafe"). Characters
    with no ASCII form are dropped; if nothing is left, the
    result is an empty string.
    """

    ascii_value = (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode("ascii")
    )

    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-")

    return slug[:max_length].rstrip("-")


def _next_free_slug(db: Session, base: str, owner_id: UUID) -> str:
    """
    ``base``, or ``base-2``, ``base-3``... whichever the owner
    has not used.
    """

    taken = set(
        db.scalars(
            select(Project.slug).where(
                Project.owner_id == owner_id,
                or_(
                    Project.slug == base,
                    # Slugs never contain % or _, so base needs
                    # no LIKE escaping.
                    Project.slug.like(f"{base}-%"),
                )
            )
        ).all()
    )

    if base not in taken:
        return base

    suffix = 2

    while f"{base}-{suffix}" in taken:
        suffix += 1

    return f"{base}-{suffix}"


def _generated_slug_base(name: str) -> str:
    # Leave room for a "-NNNNNN" suffix within the column length.
    return slugify(name, max_length=SLUG_MAX_LENGTH - 7) or DEFAULT_SLUG


def _is_slug_conflict(exc: IntegrityError) -> bool:
    diag = getattr(exc.orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None) or ""

    return "slug" in constraint or "slug" in str(exc.orig)


def _ensure_slug_available(
    db: Session,
    slug: str,
    *,
    owner_id: UUID,
    exclude_project_id: UUID | None = None,
) -> None:
    statement = select(Project.id).where(
        Project.owner_id == owner_id,
        Project.slug == slug,
    )

    if exclude_project_id is not None:
        statement = statement.where(Project.id != exclude_project_id)

    if db.scalar(statement) is not None:
        raise ProjectSlugConflictError(
            f"A project with slug '{slug}' already exists."
        )


# --- Create ----------------------------------------------------------


def create_project(
    db: Session,
    data: ProjectCreate,
    *,
    owner_id: UUID,
) -> Project:
    """
    Create a project owned by ``owner_id``.

    An explicit slug must be free among the owner's projects
    (slugs are unique per owner). Without one, a slug is
    generated from the name, adding a numeric suffix if needed;
    if a concurrent request takes it first, another is chosen.
    """

    if data.slug is not None:
        _ensure_slug_available(db, data.slug, owner_id=owner_id)

        return _insert_project(db, data, data.slug, owner_id)

    base = _generated_slug_base(data.name)

    for attempt in range(SLUG_GENERATION_ATTEMPTS):
        slug = _next_free_slug(db, base, owner_id)

        try:
            return _insert_project(db, data, slug, owner_id)

        except ProjectSlugConflictError:
            if attempt == SLUG_GENERATION_ATTEMPTS - 1:
                raise

    raise AssertionError("unreachable")


def _insert_project(
    db: Session,
    data: ProjectCreate,
    slug: str,
    owner_id: UUID,
) -> Project:
    project = Project(
        owner_id=owner_id,
        name=data.name,
        slug=slug,
        description=data.description,
    )

    db.add(project)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        if _is_slug_conflict(exc):
            raise ProjectSlugConflictError(
                f"A project with slug '{slug}' already exists."
            ) from exc

        raise

    db.refresh(project)

    return project


# --- Read ------------------------------------------------------------


def get_project(
    db: Session,
    project_id: UUID,
    *,
    owner_id: UUID,
) -> Project:
    """
    The owner's project. A project that exists but belongs to
    someone else gives the same 404 as one that does not exist,
    so IDs of other users' projects cannot be probed.
    """

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
        )
    )

    if project is None:
        raise ProjectNotFoundError("Project not found.")

    return project


def get_project_by_slug(
    db: Session,
    slug: str,
    *,
    owner_id: UUID,
) -> Project:
    project = db.scalar(
        select(Project).where(
            Project.owner_id == owner_id,
            Project.slug == slug,
        )
    )

    if project is None:
        raise ProjectNotFoundError("Project not found.")

    return project


def list_projects(
    db: Session,
    *,
    owner_id: UUID,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Project], int]:
    """
    Projects, newest first, and the total matching ``search``.

    ``search`` matches the name or slug, case-insensitively.
    """

    statement = select(Project).where(Project.owner_id == owner_id)

    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"

        statement = statement.where(
            or_(
                Project.name.ilike(pattern, escape="\\"),
                Project.slug.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(
        select(func.count()).select_from(statement.subquery())
    )

    projects = db.scalars(
        statement
        # id breaks ties so pages never overlap or skip rows.
        .order_by(Project.created_at.desc(), Project.id)
        .limit(limit)
        .offset(offset)
    ).all()

    return list(projects), total or 0


def _escape_like(value: str) -> str:
    """Make %, _ and \\ in user input match literally."""

    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def get_project_summary(
    db: Session,
    project_id: UUID,
    *,
    owner_id: UUID,
) -> dict:
    """Counts of everything the project contains."""

    project = get_project(db, project_id, owner_id=owner_id)

    dataset_count = db.scalar(
        select(func.count(Dataset.id)).where(
            Dataset.project_id == project_id
        )
    )

    dataset_version_count = db.scalar(
        select(func.count(DatasetVersion.id))
        .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        .where(Dataset.project_id == project_id)
    )

    example_count = db.scalar(
        select(func.count(DatasetExample.id))
        .join(
            DatasetVersion,
            DatasetExample.dataset_version_id == DatasetVersion.id,
        )
        .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        .where(Dataset.project_id == project_id)
    )

    experiments_by_status = dict(
        db.execute(
            select(Experiment.status, func.count(Experiment.id))
            .where(Experiment.project_id == project_id)
            .group_by(Experiment.status)
        ).all()
    )

    return {
        "project": project,
        "dataset_count": dataset_count or 0,
        "dataset_version_count": dataset_version_count or 0,
        "example_count": example_count or 0,
        "experiment_count": sum(experiments_by_status.values()),
        "experiments_by_status": experiments_by_status,
        "active_experiment_count": sum(
            count
            for status, count in experiments_by_status.items()
            if status in ACTIVE_EXPERIMENT_STATUSES
        ),
    }


# --- Update ----------------------------------------------------------


def update_project(
    db: Session,
    project_id: UUID,
    data: ProjectUpdate,
    *,
    owner_id: UUID,
) -> Project:
    """
    Apply the fields that were sent.

    The slug changes only when sent explicitly; a rename keeps
    the existing slug so links to the project keep working.
    """

    project = get_project(db, project_id, owner_id=owner_id)

    changes = {
        field: value
        for field, value in data.model_dump(exclude_unset=True).items()
        if getattr(project, field) != value
    }

    if not changes:
        return project

    if "slug" in changes:
        _ensure_slug_available(
            db,
            changes["slug"],
            owner_id=owner_id,
            exclude_project_id=project_id,
        )

    for field, value in changes.items():
        setattr(project, field, value)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        if _is_slug_conflict(exc):
            raise ProjectSlugConflictError(
                f"A project with slug '{data.slug}' "
                f"already exists."
            ) from exc

        raise

    db.refresh(project)

    return project


# --- Delete ----------------------------------------------------------


def delete_project(
    db: Session,
    project_id: UUID,
    *,
    owner_id: UUID,
    force: bool = False,
) -> None:
    """
    Delete a project.

    - An empty project is deleted.
    - A project with datasets or experiments is deleted only
      with ``force``, which removes all of them, their dataset
      versions and examples, results and evaluation results.
    - A project with queued or running experiments is never
      deleted: a worker could be writing to those rows.

    The project row and its experiments are locked while this
    is decided, so an experiment cannot be scheduled or claimed
    by a worker, and nothing new can be added to the project,
    between the checks and the delete.
    """

    try:
        project = db.scalar(
            select(Project)
            .where(
                Project.id == project_id,
                Project.owner_id == owner_id,
            )
            .with_for_update()
        )

        if project is None:
            raise ProjectNotFoundError("Project not found.")

        experiment_statuses = db.scalars(
            select(Experiment.status)
            .where(Experiment.project_id == project_id)
            .with_for_update()
        ).all()

        active_count = sum(
            status in ACTIVE_EXPERIMENT_STATUSES
            for status in experiment_statuses
        )

        if active_count:
            raise ProjectHasActiveExperimentsError(
                active_experiment_count=active_count
            )

        dataset_count = db.scalar(
            select(func.count(Dataset.id)).where(
                Dataset.project_id == project_id
            )
        )

        if (experiment_statuses or dataset_count) and not force:
            raise ProjectNotEmptyError(
                dataset_count=dataset_count or 0,
                experiment_count=len(experiment_statuses),
            )

        # Experiments reference dataset versions, and their
        # results reference dataset examples, both with ON DELETE
        # RESTRICT. Deleting experiments first (cascading to
        # results and evaluation results) removes those
        # references before the project delete cascades to
        # datasets, versions and examples. PostgreSQL 17 also
        # accepts the project delete alone, but this order does
        # not depend on how the database sequences cascades.
        #
        # Bulk deletes let PostgreSQL's ON DELETE CASCADE remove
        # the children, rather than loading every row into the
        # session for the ORM's delete-orphan cascade.
        db.execute(
            delete(Experiment)
            .where(Experiment.project_id == project_id)
            .execution_options(synchronize_session=False)
        )

        db.execute(
            delete(Project)
            .where(Project.id == project_id)
            .execution_options(synchronize_session=False)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    # Deleted rows must not be served from this session later.
    db.expunge_all()
