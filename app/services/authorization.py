"""
Resource authorization.

Every dataset, experiment and result is reached through its
project, and a user may access a project only if they own it.
These helpers load a resource together with that ownership check
in one query, and raise the same 404 whether the resource does
not exist or belongs to another user, so private resources'
existence is not revealed.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.entities import (
    Dataset,
    DatasetVersion,
    Experiment,
    ExperimentResult,
    Project,
)


class ProjectNotFoundError(NotFoundError):
    code = "PROJECT_NOT_FOUND"


class DatasetNotFoundError(NotFoundError):
    code = "DATASET_NOT_FOUND"


class DatasetVersionNotFoundError(NotFoundError):
    code = "DATASET_VERSION_NOT_FOUND"


class ExperimentNotFoundError(NotFoundError):
    code = "EXPERIMENT_NOT_FOUND"


class ExperimentResultNotFoundError(NotFoundError):
    code = "EXPERIMENT_RESULT_NOT_FOUND"


def get_owned_project(
    db: Session,
    project_id: UUID,
    owner_id: UUID,
    *,
    for_update: bool = False,
) -> Project:
    statement = select(Project).where(
        Project.id == project_id,
        Project.owner_id == owner_id,
    )

    if for_update:
        statement = statement.with_for_update()

    project = db.scalar(statement)

    if project is None:
        raise ProjectNotFoundError("Project not found.")

    return project


def get_owned_dataset(
    db: Session,
    dataset_id: UUID,
    owner_id: UUID,
    *,
    for_update: bool = False,
) -> Dataset:
    statement = (
        select(Dataset)
        .join(Project, Dataset.project_id == Project.id)
        .where(
            Dataset.id == dataset_id,
            Project.owner_id == owner_id,
        )
    )

    if for_update:
        # Locks only the dataset row, not the project.
        statement = statement.with_for_update(of=Dataset)

    dataset = db.scalar(statement)

    if dataset is None:
        raise DatasetNotFoundError("Dataset not found.")

    return dataset


def get_owned_dataset_version(
    db: Session,
    version_id: UUID,
    owner_id: UUID,
    *,
    project_id: UUID | None = None,
    dataset_id: UUID | None = None,
) -> DatasetVersion:
    """
    The owner's dataset version, optionally also requiring it to
    belong to a given project or dataset.
    """

    statement = (
        select(DatasetVersion)
        .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        .join(Project, Dataset.project_id == Project.id)
        .where(
            DatasetVersion.id == version_id,
            Project.owner_id == owner_id,
        )
    )

    if project_id is not None:
        statement = statement.where(Dataset.project_id == project_id)

    if dataset_id is not None:
        statement = statement.where(Dataset.id == dataset_id)

    version = db.scalar(statement)

    if version is None:
        raise DatasetVersionNotFoundError("Dataset version not found.")

    return version


def get_owned_experiment(
    db: Session,
    experiment_id: UUID,
    owner_id: UUID,
    *,
    for_update: bool = False,
) -> Experiment:
    statement = (
        select(Experiment)
        .join(Project, Experiment.project_id == Project.id)
        .where(
            Experiment.id == experiment_id,
            Project.owner_id == owner_id,
        )
    )

    if for_update:
        # Locks only the experiment row, not the project.
        statement = statement.with_for_update(of=Experiment)

    experiment = db.scalar(statement)

    if experiment is None:
        raise ExperimentNotFoundError("Experiment not found.")

    return experiment


def get_owned_result(
    db: Session,
    result_id: UUID,
    owner_id: UUID,
) -> ExperimentResult:
    result = db.scalar(
        select(ExperimentResult)
        .join(Experiment, ExperimentResult.experiment_id == Experiment.id)
        .join(Project, Experiment.project_id == Project.id)
        .where(
            ExperimentResult.id == result_id,
            Project.owner_id == owner_id,
        )
    )

    if result is None:
        raise ExperimentResultNotFoundError("Experiment result not found.")

    return result
