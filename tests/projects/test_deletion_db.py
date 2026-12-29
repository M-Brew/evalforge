"""
Deleting datasets and experiments against a real PostgreSQL
database: what is refused while in use, and that a delete removes
everything under the item and nothing else.

Runs only when TEST_DATABASE_URL is set; see
test_project_service_db.py.
"""

import uuid

import pytest
from sqlalchemy import select

from app.models.entities import Dataset, DatasetVersion, Experiment, User
from app.services.authorization import (
    DatasetNotFoundError,
    ExperimentNotFoundError,
)
from app.services.dataset_service import DatasetInUseError, delete_dataset
from app.services.experiment_service import (
    ExperimentActiveError,
    delete_experiment,
    schedule_experiment,
)
from app.services.project_service import delete_project

from tests.projects.test_project_service_db import (  # noqa: F401 (fixtures)
    TEST_DATABASE_URL,
    db,
    new_project,
    owner,
    populate,
    rows_for,
    tag,
)


pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL tests.",
)


def experiments_of(db, project):
    return db.scalars(
        select(Experiment)
        .where(Experiment.project_id == project.id)
        .order_by(Experiment.name)
    ).all()


@pytest.fixture
def stranger(db) -> User:
    user = User(
        email=f"stranger-{uuid.uuid4().hex[:10]}@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    return user


# --- Experiments -----------------------------------------------------


@pytest.mark.parametrize(
    "status",
    ["pending", "completed", "completed_with_errors", "failed"],
)
def test_finished_or_pending_experiment_is_deleted_with_its_results(
    db, owner, tag, status
):
    project = new_project(db, owner, f"Exp {tag}")
    populate(db, project, experiment_statuses=(status, "completed"))
    # With status "completed" both experiments have the same name.
    doomed = next(
        e for e in experiments_of(db, project) if e.name == f"exp-{status}"
    )
    before = rows_for(db, project.id)

    delete_experiment(db, doomed.id, owner_id=owner.id)

    after = rows_for(db, project.id)
    assert after["experiments"] == before["experiments"] - 1
    assert after["results"] == before["results"] - 2
    assert after["evaluations"] == before["evaluations"] - 2
    # The dataset is untouched.
    assert after["examples"] == before["examples"]


@pytest.mark.parametrize("status", ["queued", "running"])
def test_active_experiment_is_not_deleted(db, owner, tag, status):
    project = new_project(db, owner, f"Active {tag}")
    populate(db, project, experiment_statuses=(status,))
    [experiment] = experiments_of(db, project)
    before = rows_for(db, project.id)

    with pytest.raises(ExperimentActiveError) as error:
        delete_experiment(db, experiment.id, owner_id=owner.id)

    assert error.value.status_code == 409
    assert error.value.details == {"status": status}
    assert rows_for(db, project.id) == before


def test_deleted_experiment_cannot_be_run(db, owner, tag):
    project = new_project(db, owner, f"Run {tag}")
    populate(db, project, experiment_statuses=("pending",))
    [experiment] = experiments_of(db, project)

    delete_experiment(db, experiment.id, owner_id=owner.id)

    with pytest.raises(ExperimentNotFoundError):
        schedule_experiment(db, experiment.id, owner_id=owner.id)


def test_other_users_experiment_is_not_found(db, owner, stranger, tag):
    project = new_project(db, owner, f"Mine {tag}")
    populate(db, project)
    [experiment] = experiments_of(db, project)

    with pytest.raises(ExperimentNotFoundError):
        delete_experiment(db, experiment.id, owner_id=stranger.id)

    assert rows_for(db, project.id)["experiments"] == 1


# --- Datasets --------------------------------------------------------


def test_unused_dataset_is_deleted_with_versions_and_examples(db, owner, tag):
    project = new_project(db, owner, f"Data {tag}")
    dataset = populate(db, project, experiment_statuses=())
    db.add(DatasetVersion(dataset_id=dataset.id, version=2))
    db.commit()

    delete_dataset(db, dataset.id, owner_id=owner.id)

    rows = rows_for(db, project.id)
    assert rows["datasets"] == rows["versions"] == rows["examples"] == 0
    assert rows["projects"] == 1


@pytest.mark.parametrize("status", ["pending", "completed", "running"])
def test_dataset_used_by_an_experiment_is_not_deleted(db, owner, tag, status):
    project = new_project(db, owner, f"Used {tag}")
    dataset = populate(db, project, experiment_statuses=(status, "failed"))
    before = rows_for(db, project.id)

    with pytest.raises(DatasetInUseError) as error:
        delete_dataset(db, dataset.id, owner_id=owner.id)

    assert error.value.status_code == 409
    assert error.value.code == "DATASET_IN_USE"
    assert error.value.details["experiment_count"] == 2
    assert {e["status"] for e in error.value.details["experiments"]} == {
        status,
        "failed",
    }
    assert "exp-failed" in error.value.message
    assert rows_for(db, project.id) == before


def test_dataset_can_be_deleted_once_its_experiments_are(db, owner, tag):
    project = new_project(db, owner, f"Later {tag}")
    dataset = populate(db, project)

    for experiment in experiments_of(db, project):
        delete_experiment(db, experiment.id, owner_id=owner.id)

    delete_dataset(db, dataset.id, owner_id=owner.id)

    assert db.get(Dataset, dataset.id) is None


def test_other_datasets_are_left_alone(db, owner, tag):
    project = new_project(db, owner, f"Two {tag}")
    doomed = populate(db, project, experiment_statuses=())
    kept = populate(db, project)

    delete_dataset(db, doomed.id, owner_id=owner.id)

    assert db.get(Dataset, kept.id) is not None
    assert rows_for(db, project.id)["examples"] == 2


def test_other_users_dataset_is_not_found(db, owner, stranger, tag):
    project = new_project(db, owner, f"Private {tag}")
    dataset = populate(db, project, experiment_statuses=())

    with pytest.raises(DatasetNotFoundError):
        delete_dataset(db, dataset.id, owner_id=stranger.id)

    assert db.get(Dataset, dataset.id) is not None


# --- Projects --------------------------------------------------------


def test_project_can_be_deleted_once_emptied(db, owner, tag):
    project = new_project(db, owner, f"Empty later {tag}")
    dataset = populate(db, project)

    for experiment in experiments_of(db, project):
        delete_experiment(db, experiment.id, owner_id=owner.id)
    delete_dataset(db, dataset.id, owner_id=owner.id)

    delete_project(db, project.id, owner_id=owner.id)

    assert set(rows_for(db, project.id).values()) == {0}
