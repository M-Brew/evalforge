"""
Deletes racing other writes, between separate connections: a
dataset cannot be deleted from under an experiment being created
on it, and an experiment cannot be deleted while it is being
scheduled.
"""

import threading

import pytest
from sqlalchemy import select, update

from app.models.entities import Dataset, Experiment
from app.services.dataset_service import DatasetInUseError, delete_dataset
from app.services.experiment_service import (
    ExperimentActiveError,
    delete_experiment,
)


def in_thread(target):
    """Run target in a thread; return (thread, outcome dict)."""

    outcome = {}

    def run():
        try:
            outcome["value"] = target()
        except Exception as exc:  # noqa: BLE001 - reported to the test
            outcome["error"] = exc

    thread = threading.Thread(target=run)
    thread.start()
    return thread, outcome


def test_dataset_delete_waits_for_an_experiment_being_created(
    session_factory, make_user, make_project, make_version
):
    owner = make_user()
    project = make_project(owner)
    version = make_version(project)

    # Another request is creating an experiment on the version: it
    # has inserted the row but not committed.
    creating = session_factory()
    creating.add(
        Experiment(
            project_id=project.id,
            dataset_version_id=version.id,
            name="being created",
            status="pending",
            model_provider="test",
            model_name="model",
            model_parameters={},
            prompt_template="{{ question }}",
            evaluator_config={"evaluators": []},
        )
    )
    creating.flush()

    deleting = session_factory()
    thread, outcome = in_thread(
        lambda: delete_dataset(
            deleting, version.dataset_id, owner_id=owner.id
        )
    )

    # The delete waits on the version row the insert references.
    thread.join(timeout=1)
    assert thread.is_alive()

    creating.commit()
    creating.close()

    thread.join(timeout=10)
    deleting.close()

    assert isinstance(outcome.get("error"), DatasetInUseError)

    with session_factory() as db:
        assert db.get(Dataset, version.dataset_id) is not None


def test_experiment_delete_waits_for_scheduling(
    session_factory, make_user, make_project, make_version, make_experiment
):
    owner = make_user()
    project = make_project(owner)
    experiment = make_experiment(project, make_version(project))

    # Scheduling has moved the experiment to queued but not yet
    # committed.
    scheduling = session_factory()
    scheduling.execute(
        update(Experiment)
        .where(Experiment.id == experiment.id, Experiment.status == "pending")
        .values(status="queued")
    )

    deleting = session_factory()
    thread, outcome = in_thread(
        lambda: delete_experiment(deleting, experiment.id, owner_id=owner.id)
    )

    thread.join(timeout=1)
    assert thread.is_alive()

    scheduling.commit()
    scheduling.close()

    thread.join(timeout=10)
    deleting.close()

    assert isinstance(outcome.get("error"), ExperimentActiveError)

    with session_factory() as db:
        assert db.scalar(
            select(Experiment.status).where(Experiment.id == experiment.id)
        ) == "queued"
