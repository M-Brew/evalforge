from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError
from app.datasets.parser import (
    DatasetImportError,
    parse_dataset_file,
)
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
)
from app.schemas.datasets import DatasetCreate
from app.services.authorization import (
    DatasetNotFoundError,
    DatasetVersionNotFoundError,
    ProjectNotFoundError,
    get_owned_dataset,
    get_owned_dataset_version,
    get_owned_project,
)

__all__ = [
    "DatasetImportError",
    "DatasetNotFoundError",
    "DatasetVersionNotFoundError",
    "FileTooLargeError",
    "MAX_IMPORT_SIZE_BYTES",
    "ProjectNotFoundError",
    "create_dataset",
    "get_dataset",
    "get_dataset_version",
    "import_dataset_version",
    "list_dataset_examples",
    "list_dataset_versions",
    "list_datasets",
]


MAX_IMPORT_SIZE_BYTES = 10 * 1024 * 1024


class FileTooLargeError(ApplicationError):
    code = "FILE_TOO_LARGE"
    status_code = 413


def create_dataset(
    db: Session,
    data: DatasetCreate,
    *,
    owner_id: UUID,
) -> Dataset:

    get_owned_project(db, data.project_id, owner_id)

    dataset = Dataset(
        project_id=data.project_id,
        name=data.name,
        description=data.description,
    )

    db.add(dataset)

    db.commit()
    db.refresh(dataset)

    return dataset


def get_dataset(
    db: Session,
    dataset_id: UUID,
    *,
    owner_id: UUID,
) -> Dataset:

    return get_owned_dataset(db, dataset_id, owner_id)


def list_datasets(
    db: Session,
    project_id: UUID,
    *,
    owner_id: UUID,
) -> list[Dataset]:

    get_owned_project(db, project_id, owner_id)

    statement = (
        select(Dataset)
        .where(
            Dataset.project_id == project_id
        )
        .order_by(
            Dataset.created_at.desc()
        )
    )

    return list(
        db.scalars(statement).all()
    )


def import_dataset_version(
    db: Session,
    dataset_id: UUID,
    filename: str,
    file_content: bytes,
    *,
    owner_id: UUID,
) -> tuple[DatasetVersion, int]:

    if len(file_content) > MAX_IMPORT_SIZE_BYTES:
        raise FileTooLargeError(
            "File exceeds the maximum allowed size of 10 MB."
        )

    # Checked before parsing so an unauthorised caller cannot
    # make the API parse a large file.
    get_owned_dataset(db, dataset_id, owner_id)
    db.rollback()

    # Parse and validate before opening the write transaction.
    examples = parse_dataset_file(
        filename=filename,
        file_content=file_content,
    )

    try:
        # Lock the dataset row so concurrent imports for the
        # same dataset cannot calculate the same version number.
        dataset = get_owned_dataset(
            db,
            dataset_id,
            owner_id,
            for_update=True,
        )

        current_version = db.scalar(
            select(
                func.max(DatasetVersion.version)
            ).where(
                DatasetVersion.dataset_id == dataset.id
            )
        )

        next_version = (
            current_version or 0
        ) + 1

        version = DatasetVersion(
            dataset_id=dataset.id,
            version=next_version,
        )

        db.add(version)
        db.flush()

        records = [
            DatasetExample(
                dataset_version_id=version.id,
                external_id=example.external_id,
                input=example.input,
                reference_answer=example.reference_answer,
                reference_context=example.reference_context,
                metadata_=example.metadata,
            )
            for example in examples
        ]

        db.add_all(records)

        db.commit()
        db.refresh(version)

        return version, len(records)

    except Exception:
        db.rollback()
        raise


def list_dataset_versions(
    db: Session,
    dataset_id: UUID,
    *,
    owner_id: UUID,
) -> list[tuple[DatasetVersion, int]]:

    dataset = get_dataset(
        db,
        dataset_id,
        owner_id=owner_id,
    )

    statement = (
        select(
            DatasetVersion,
            func.count(DatasetExample.id).label(
                "example_count"
            ),
        )
        .outerjoin(
            DatasetExample,
            DatasetExample.dataset_version_id
            == DatasetVersion.id,
        )
        .where(
            DatasetVersion.dataset_id == dataset.id
        )
        .group_by(
            DatasetVersion.id
        )
        .order_by(
            DatasetVersion.version.desc()
        )
    )

    return [
        (version, count)
        for version, count in db.execute(statement).all()
    ]


def list_dataset_examples(
    db: Session,
    version_id: UUID,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[DatasetExample], int]:
    """
    A page of a version's examples. Callers must have checked
    access to the version (see get_dataset_version).
    """

    if page < 1:
        raise ValueError(
            "Page must be greater than zero."
        )

    if not 1 <= page_size <= 200:
        raise ValueError(
            "Page size must be between 1 and 200."
        )

    count_statement = (
        select(func.count(DatasetExample.id))
        .where(
            DatasetExample.dataset_version_id == version_id
        )
    )

    total = db.scalar(count_statement) or 0

    statement = (
        select(DatasetExample)
        .where(
            DatasetExample.dataset_version_id == version_id
        )
        .order_by(
            DatasetExample.created_at,
            DatasetExample.id,
        )
        .offset(
            (page - 1) * page_size
        )
        .limit(page_size)
    )

    records = list(
        db.scalars(statement).all()
    )

    return records, total


def get_dataset_version(
    db: Session,
    dataset_id: UUID,
    version_id: UUID,
    *,
    owner_id: UUID,
) -> DatasetVersion:

    return get_owned_dataset_version(
        db,
        version_id,
        owner_id,
        dataset_id=dataset_id,
    )
