"""
API-wide behaviour: the error contract and request IDs.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()

    yield TestClient(app, raise_server_exceptions=False)

    app.dependency_overrides.clear()


def test_unknown_route_uses_the_error_contract(client):
    response = client.get("/api/v1/nothing-here")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "RESOURCE_NOT_FOUND", "message": "Not Found"}
    }


def test_validation_errors_use_the_error_contract(client):
    response = client.post("/api/v1/projects", json={"name": ""})

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["loc"] == ["body", "name"]
    # Submitted values are never echoed back.
    assert "input" not in body["details"][0]


@pytest.fixture
def production_errors():
    """
    Debug mode (the development default) shows tracebacks; the
    error handler applies with debug off, as in production.
    """

    debug = app.debug
    app.debug = False
    app.middleware_stack = None

    yield

    app.debug = debug
    app.middleware_stack = None


def test_unexpected_errors_hide_internals(client, production_errors):
    with patch(
        "app.api.v1.projects.list_projects",
        side_effect=RuntimeError("password=hunter2 in a stack trace"),
    ):
        response = client.get("/api/v1/projects")

    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text
    # The request ID lets the error be found in the logs.
    assert body["details"]["request_id"] == response.headers["X-Request-ID"]


def test_request_id_is_generated(client):
    response = client.get("/api/v1/health/live")

    assert uuid.UUID(response.headers["X-Request-ID"])


def test_valid_client_request_id_is_kept(client):
    response = client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "frontend-abc.123"},
    )

    assert response.headers["X-Request-ID"] == "frontend-abc.123"


@pytest.mark.parametrize(
    "supplied",
    ["x" * 129, "has spaces", "line\nbreak", "<script>"],
)
def test_unsafe_client_request_id_is_replaced(client, supplied):
    response = client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": supplied},
    )

    assert response.headers["X-Request-ID"] != supplied
    assert uuid.UUID(response.headers["X-Request-ID"])


def test_api_metrics_are_labelled_by_route_template(client):
    project_id = uuid.uuid4()

    with patch("app.api.v1.projects.get_project", return_value=None):
        client.get(f"/api/v1/projects/{project_id}")

    metrics = client.get("/metrics").text

    assert 'route="/api/v1/projects/{project_id}"' in metrics
    # IDs never become label values.
    assert str(project_id) not in metrics
