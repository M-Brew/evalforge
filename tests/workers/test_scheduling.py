"""
POST /api/v1/experiments/{id}/run, with the service mocked.

These cover the HTTP contract: status codes and error bodies. The
scheduling transaction itself (status change plus outbox event,
the active-experiment limit, ownership) is tested against
PostgreSQL in tests/integration/test_outbox.py.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.services.experiment_service import (
    ActiveExperimentLimitError,
    ExperimentNotFoundError,
    ExperimentNotPendingError,
    ScheduledExperiment,
)


SCHEDULE = "app.api.v1.experiments.schedule_experiment"


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()

    yield TestClient(app)

    app.dependency_overrides.clear()


def run_url(experiment_id) -> str:
    return f"/api/v1/experiments/{experiment_id}/run"


def test_pending_experiment_is_scheduled(client, current_user):
    experiment_id = uuid.uuid4()
    scheduled = ScheduledExperiment(
        experiment_id=experiment_id,
        task_id="task-1",
        outbox_event_id=uuid.uuid4(),
    )

    with patch(SCHEDULE, return_value=scheduled) as schedule:
        response = client.post(run_url(experiment_id))

    assert response.status_code == 202
    assert response.json() == {
        "experiment_id": str(experiment_id),
        "task_id": "task-1",
        "status": "queued",
        "message": "Experiment scheduled successfully.",
    }
    assert schedule.call_args.kwargs == {"owner_id": current_user.id}


def test_scheduling_never_publishes_to_the_broker(client):
    # The API only writes the outbox; the dispatcher publishes.
    scheduled = ScheduledExperiment(uuid.uuid4(), "task-1", uuid.uuid4())

    with (
        patch(SCHEDULE, return_value=scheduled),
        patch(
            "app.workers.celery_app.celery_app.send_task"
        ) as send_task,
    ):
        client.post(run_url(uuid.uuid4()))

    send_task.assert_not_called()


@pytest.mark.parametrize(
    "error, status, code",
    [
        (
            ExperimentNotFoundError("Experiment not found."),
            404,
            "EXPERIMENT_NOT_FOUND",
        ),
        (
            ExperimentNotPendingError("Only pending experiments can be scheduled."),
            409,
            "EXPERIMENT_NOT_PENDING",
        ),
        (
            ActiveExperimentLimitError("Too many."),
            429,
            "ACTIVE_EXPERIMENT_LIMIT",
        ),
    ],
)
def test_scheduling_errors(client, error, status, code):
    with patch(SCHEDULE, side_effect=error):
        response = client.post(run_url(uuid.uuid4()))

    assert response.status_code == status
    assert response.json() == {
        "error": {"code": code, "message": error.message},
    }


def test_progress_for_missing_experiment_returns_404(client):
    with patch(
        "app.api.v1.experiments.get_experiment",
        side_effect=ExperimentNotFoundError("Experiment not found."),
    ):
        response = client.get(
            f"/api/v1/experiments/{uuid.uuid4()}/progress"
        )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "EXPERIMENT_NOT_FOUND"
