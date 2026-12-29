from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError, ConflictError
from app.datasets.parser import (
    DatasetImportError,
    parse_dataset_file,
)
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    Experiment,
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
    "DatasetInUseError",
    "DatasetNotFoundError",
    "DatasetVersionNotFoundError",
    "FileTooLargeError",
    "MAX_IMPORT_SIZE_BYTES",
    "ProjectNotFoundError",
    "create_dataset",
    "delete_dataset",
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


# Experiments named in the error when a dataset is in use.
MAX_LISTED_EXPERIMENTS = 5


class DatasetInUseError(ConflictError):
    """Experiments use one of the dataset's versions."""

    def __init__(self, experiments: list[tuple[UUID, str, str]]):
        self.experiment_count = len(experiments)

        listed = experiments[:MAX_LISTED_EXPERIMENTS]
        names = ", ".join(f"'{name}'" for _, name, _ in listed)
        more = self.experiment_count - len(listed)

        if more:
            names += f" and {more} more"

        super().__init__(
            f"The dataset is used by {self.experiment_count} "
            f"experiment(s): {names}. Delete those experiments "
            f"before deleting the dataset.",
            code="DATASET_IN_USE",
            details={
                "experiment_count": self.experiment_count,
                "experiments": [
                    {
                        "id": str(experiment_id),
                        "name": name,
                        "status": status,
                    }
                    for experiment_id, name, status in listed
                ],
            },
        )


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
                reference_doc_ids=example.reference_doc_ids,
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


def delete_dataset(
    db: Session,
    dataset_id: UUID,
    *,
    owner_id: UUID,
) -> None:
    """
    Delete a dataset with its versions and examples.

    Refused with DatasetInUseError (409) while any experiment, of
    any status, uses one of its versions: the experiment's
    results point at the examples. Delete the experiments first.

    The dataset row and its version rows are locked first. An
    experiment being created on one of the versions holds a key
    share lock on that version, so the check waits for it and
    then sees it. An experiment created afterwards waits for this
    delete and then fails its foreign key check. A concurrent
    import waits on the dataset row and then finds it gone.
    """

    try:
        get_owned_dataset(db, dataset_id, owner_id, for_update=True)

        version_ids = db.scalars(
            select(DatasetVersion.id)
            .where(DatasetVersion.dataset_id == dataset_id)
            .with_for_update()
        ).all()

        experiments = []

        if version_ids:
            experiments = [
                tuple(row)
                for row in db.execute(
                    select(
                        Experiment.id,
                        Experiment.name,
                        Experiment.status,
                    )
                    .where(Experiment.dataset_version_id.in_(version_ids))
                    .order_by(Experiment.created_at.desc())
                ).all()
            ]

        if experiments:
            raise DatasetInUseError(experiments)

        # ON DELETE CASCADE removes the versions and examples.
        db.execute(
            delete(Dataset)
            .where(Dataset.id == dataset_id)
            .execution_options(synchronize_session=False)
        )

        db.commit()

    except IntegrityError as exc:
        # An experiment referencing a version slipped past the
        # check (the RESTRICT foreign key caught it).
        db.rollback()
        raise ConflictError(
            "The dataset is used by an experiment. Delete the "
            "experiments that use it before deleting the dataset.",
            code="DATASET_IN_USE",
        ) from exc

    except Exception:
        db.rollback()
        raise

    db.expunge_all()
