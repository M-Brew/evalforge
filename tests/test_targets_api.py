import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.adapters.http_target import TargetError, TargetResponse
from app.adapters.target_config import HttpTarget
from app.db.session import get_db
from app.main import app
from app.models.entities import DatasetExample
from app.services.target_service import (
    DatasetExampleNotFoundError,
    try_target,
)


URL = "https://rag.example.com/query"


class FakeTarget:

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requests = []

    def call(self, request):
        self.requests.append(request)

        if self.error:
            raise self.error

        return self.response


def database_with(example):
    db = MagicMock()
    db.scalars.return_value.first.return_value = example
    return db


EXAMPLE = DatasetExample(
    id=uuid.uuid4(),
    external_id="tel-002",
    input={"question": "Q?"},
)


def call(adapter, example=EXAMPLE):
    with patch("app.services.target_service.get_owned_dataset_version"):
        return try_target(
            database_with(example),
            target=HttpTarget(url=URL, parameters={"top_k": 2}),
            project_id=uuid.uuid4(),
            dataset_version_id=uuid.uuid4(),
            owner_id=uuid.uuid4(),
            adapter=adapter,
        )


def test_returns_what_an_experiment_would_read():
    adapter = FakeTarget(TargetResponse(
        answer="7 days.",
        contexts=[{"id": "d1", "text": "T", "rank": 1, "score": None}],
        latency_ms=42,
    ))

    result = call(adapter)

    assert result["ok"] is True
    assert result["answer"] == "7 days."
    assert result["contexts"][0]["id"] == "d1"
    assert result["latency_ms"] == 42
    assert result["external_id"] == "tel-002"
    [request] = adapter.requests
    assert request.input == {"question": "Q?"}
    assert request.target.parameters == {"top_k": 2}


def test_reports_a_mapping_failure_with_the_response():
    error = TargetError("The endpoint's response has no answer at 'answer'.", body={"reply": "7 days"})

    result = call(FakeTarget(error=error))

    assert result["ok"] is False
    assert "no answer at 'answer'" in result["error"]
    assert '"reply": "7 days"' in result["response_excerpt"]


def test_long_responses_are_cut():
    error = TargetError("x", body={"text": "y" * 5000})

    result = call(FakeTarget(error=error))

    assert len(result["response_excerpt"]) < 2100


def test_missing_example_is_not_found():
    with pytest.raises(DatasetExampleNotFoundError):
        call(FakeTarget(), example=None)


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.pop(get_db, None)


def test_route_validates_the_target(client):
    response = client.post("/api/v1/targets/test", json={
        "project_id": str(uuid.uuid4()),
        "dataset_version_id": str(uuid.uuid4()),
        "target": {"url": "file:///etc/passwd"},
    })

    assert response.status_code == 422


def test_route_returns_the_result(client):
    result = {
        "ok": False,
        "example_id": str(EXAMPLE.id),
        "external_id": "tel-002",
        "error": "The endpoint returned HTTP 404: nope",
    }

    with patch("app.api.v1.targets.try_target", return_value=result) as service:
        response = client.post("/api/v1/targets/test", json={
            "project_id": str(uuid.uuid4()),
            "dataset_version_id": str(uuid.uuid4()),
            "target": {"url": URL, "mode": "retrieval"},
        })

    assert response.status_code == 200
    assert response.json()["error"] == "The endpoint returned HTTP 404: nope"
    assert service.call_args.kwargs["target"].mode == "retrieval"
