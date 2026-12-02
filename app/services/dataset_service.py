from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.datasets.parser import (
    DatasetImportError,
    parse_dataset_file,
)
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    Project,
)
from app.schemas.datasets import DatasetCreate


MAX_IMPORT_SIZE_BYTES = 10 * 1024 * 1024


class DatasetNotFoundError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


def create_dataset(
    db: Session,
    data: DatasetCreate,
) -> Dataset:

    project = db.get(
        Project,
        data.project_id,
    )

    if project is None:
        raise ProjectNotFoundError(
            "The specified project does not exist."
        )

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
) -> Dataset:

    dataset = db.get(
        Dataset,
        dataset_id,
    )

    if dataset is None:
        raise DatasetNotFoundError(
            "Dataset not found."
        )

    return dataset


def list_datasets(
    db: Session,
    project_id: UUID,
) -> list[Dataset]:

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
) -> tuple[DatasetVersion, int]:

    if len(file_content) > MAX_IMPORT_SIZE_BYTES:
        raise DatasetImportError(
            "File exceeds the maximum allowed size of 10 MB."
        )

    # Parse and validate before opening the database transaction.
    examples = parse_dataset_file(
        filename=filename,
        file_content=file_content,
    )

    try:
        # Lock the dataset row so concurrent imports for the
        # same dataset cannot calculate the same version number.
        dataset = db.scalar(
            select(Dataset)
            .where(Dataset.id == dataset_id)
            .with_for_update()
        )

        if dataset is None:
            raise DatasetNotFoundError(
                "Dataset not found."
            )

        current_version = db.scalar(
            select(
                func.max(DatasetVersion.version)
            ).where(
                DatasetVersion.dataset_id == dataset_id
            )
        )

        next_version = (
            current_version or 0
        ) + 1

        version = DatasetVersion(
            dataset_id=dataset_id,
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
) -> list[tuple[DatasetVersion, int]]:

    dataset = get_dataset(
        db,
        dataset_id,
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

    if page < 1:
        raise ValueError(
            "Page must be greater than zero."
        )

    if not 1 <= page_size <= 200:
        raise ValueError(
            "Page size must be between 1 and 200."
        )

    version = db.get(
        DatasetVersion,
        version_id,
    )

    if version is None:
        raise DatasetNotFoundError(
            "Dataset version not found."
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
) -> DatasetVersion:

    statement = (
        select(DatasetVersion)
        .where(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset_id,
        )
    )

    version = db.scalar(statement)

    if version is None:
        raise DatasetNotFoundError(
            "Dataset version not found."
        )

    return version