"""
POST /api/v1/experiments/{id}/run schedules a Celery task.

The database session is a mock and apply_async is patched, so
these tests need neither PostgreSQL nor Redis. The atomic
pending -> queued UPDATE is represented by its rowcount; that
PostgreSQL enforces it under concurrency is not tested here.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider

from app.db.session import get_db
from app.main import app
from app.models.entities import Experiment


APPLY_ASYNC = "app.api.v1.experiments.execute_experiment.apply_async"


def make_session(*, rowcount: int, exists: bool = True) -> MagicMock:
    session = MagicMock()
    session.execute.return_value.rowcount = rowcount
    session.get.return_value = Experiment() if exists else None
    return session


@pytest.fixture
def client_for():
    def build(session):
        app.dependency_overrides[get_db] = lambda: session
        return TestClient(app)

    yield build

    app.dependency_overrides.clear()


def run_url(experiment_id) -> str:
    return f"/api/v1/experiments/{experiment_id}/run"


def statement_params(call) -> dict:
    return call.args[0].compile().params


def test_pending_experiment_is_scheduled(client_for):
    experiment_id = uuid.uuid4()
    session = make_session(rowcount=1)

    with patch(APPLY_ASYNC) as apply_async:
        response = client_for(session).post(run_url(experiment_id))

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert body["experiment_id"] == str(experiment_id)

    apply_async.assert_called_once()
    call = apply_async.call_args
    assert call.kwargs["task_id"] == body["task_id"]
    assert call.kwargs["args"] == [str(experiment_id)]
    assert "trace_context" in call.kwargs["kwargs"]

    # Ownership is committed before the task is published.
    params = statement_params(session.execute.call_args_list[0])
    assert params["status"] == "queued"
    assert params["celery_task_id"] == body["task_id"]
    assert params["status_1"] == "pending"
    session.commit.assert_called_once()


def test_experiment_that_is_not_pending_is_rejected(client_for):
    session = make_session(rowcount=0, exists=True)

    with patch(APPLY_ASYNC) as apply_async:
        response = client_for(session).post(run_url(uuid.uuid4()))

    assert response.status_code == 409
    apply_async.assert_not_called()
    session.commit.assert_not_called()


def test_second_request_for_the_same_experiment_is_rejected(client_for):
    # The first request's UPDATE matches the pending row; the
    # second finds it already queued and matches nothing.
    session = make_session(rowcount=1)
    session.execute.side_effect = [
        MagicMock(rowcount=1),
        MagicMock(rowcount=0),
    ]
    experiment_id = uuid.uuid4()
    client = client_for(session)

    with patch(APPLY_ASYNC) as apply_async:
        first = client.post(run_url(experiment_id))
        second = client.post(run_url(experiment_id))

    assert first.status_code == 202
    assert second.status_code == 409
    apply_async.assert_called_once()


def test_missing_experiment_returns_404(client_for):
    session = make_session(rowcount=0, exists=False)

    with patch(APPLY_ASYNC) as apply_async:
        response = client_for(session).post(run_url(uuid.uuid4()))

    assert response.status_code == 404
    apply_async.assert_not_called()


def test_broker_failure_returns_503_and_restores_pending(client_for):
    session = make_session(rowcount=1)

    with patch(
        APPLY_ASYNC,
        side_effect=ConnectionError("Redis unavailable"),
    ):
        response = client_for(session).post(run_url(uuid.uuid4()))

    assert response.status_code == 503

    queued, restored = session.execute.call_args_list
    queued_params = statement_params(queued)
    restored_params = statement_params(restored)

    assert restored_params["status"] == "pending"
    assert restored_params["celery_task_id"] is None
    # Only the row this request queued is restored.
    assert restored_params["status_1"] == "queued"
    assert (
        restored_params["celery_task_id_1"]
        == queued_params["celery_task_id"]
    )
    assert session.commit.call_count == 2


def test_trace_context_is_injected_from_the_active_span(client_for):
    session = make_session(rowcount=1)
    tracer = TracerProvider().get_tracer("test")

    with (
        patch("app.api.v1.experiments.tracer", tracer),
        patch(APPLY_ASYNC) as apply_async,
    ):
        client_for(session).post(run_url(uuid.uuid4()))

    trace_context = apply_async.call_args.kwargs["kwargs"][
        "trace_context"
    ]
    assert trace_context["traceparent"].startswith("00-")


def test_progress_for_missing_experiment_returns_404(client_for):
    session = MagicMock()
    session.scalar.return_value = None

    response = client_for(session).get(
        f"/api/v1/experiments/{uuid.uuid4()}/progress"
    )

    assert response.status_code == 404
