"""
HTTP behaviour of /api/v1/projects with the service mocked:
routing, validation and the mapping of service errors to status
codes. Service behaviour is tested against PostgreSQL in
test_project_service_db.py.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models.entities import Project
from app.services.project_service import (
    ProjectHasActiveExperimentsError,
    ProjectNotEmptyError,
    ProjectNotFoundError,
    ProjectSlugConflictError,
)


ROUTER = "app.api.v1.projects"


def make_project(**overrides) -> Project:
    now = datetime.now(timezone.utc)

    values = {
        "id": uuid.uuid4(),
        "name": "Telecom Support",
        "slug": "telecom-support",
        "description": None,
        "created_at": now,
        "updated_at": now,
    }
    values.update(overrides)

    return Project(**values)


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()

    yield TestClient(app)

    app.dependency_overrides.clear()


def test_create_project(client):
    project = make_project()

    with patch(f"{ROUTER}.create_project", return_value=project) as create:
        response = client.post(
            "/api/v1/projects",
            json={"name": "Telecom Support", "description": ""},
        )

    assert response.status_code == 201
    assert response.json()["slug"] == "telecom-support"
    data = create.call_args.args[1]
    assert data.description is None


def test_create_project_with_taken_slug_returns_409(client):
    with patch(
        f"{ROUTER}.create_project",
        side_effect=ProjectSlugConflictError("taken"),
    ):
        response = client.post(
            "/api/v1/projects",
            json={"name": "Telecom", "slug": "telecom"},
        )

    assert response.status_code == 409


def test_create_project_with_invalid_body_returns_422(client):
    with patch(f"{ROUTER}.create_project") as create:
        response = client.post("/api/v1/projects", json={"name": "  "})

    assert response.status_code == 422
    create.assert_not_called()


def test_list_projects_returns_array_and_total_header(client, current_user):
    projects = [make_project(), make_project(slug="other")]

    with patch(
        f"{ROUTER}.list_projects",
        return_value=(projects, 7),
    ) as list_projects:
        response = client.get(
            "/api/v1/projects?search=tel&limit=2&offset=4"
        )

    assert response.status_code == 200
    # A bare array, as the frontend expects.
    assert [p["slug"] for p in response.json()] == [
        "telecom-support",
        "other",
    ]
    assert response.headers["X-Total-Count"] == "7"
    assert list_projects.call_args.kwargs == {
        # Only the current user's projects are listed.
        "owner_id": current_user.id,
        "search": "tel",
        "limit": 2,
        "offset": 4,
    }


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_list_projects_rejects_bad_paging(client, query):
    response = client.get(f"/api/v1/projects?{query}")

    assert response.status_code == 422


def test_get_project(client):
    project = make_project()

    with patch(f"{ROUTER}.get_project", return_value=project):
        response = client.get(f"/api/v1/projects/{project.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(project.id)


def test_get_project_by_slug(client):
    project = make_project()

    with patch(
        f"{ROUTER}.get_project_by_slug",
        return_value=project,
    ) as get_by_slug:
        response = client.get("/api/v1/projects/by-slug/telecom-support")

    assert response.status_code == 200
    assert get_by_slug.call_args.args[1] == "telecom-support"


@pytest.mark.parametrize(
    ("method", "path", "function"),
    [
        ("get", "/{id}", "get_project"),
        ("get", "/{id}/summary", "get_project_summary"),
        ("patch", "/{id}", "update_project"),
        ("delete", "/{id}", "delete_project"),
        ("get", "/by-slug/missing", "get_project_by_slug"),
    ],
)
def test_missing_project_returns_404(client, method, path, function):
    url = "/api/v1/projects" + path.format(id=uuid.uuid4())
    kwargs = {"json": {"name": "x"}} if method == "patch" else {}

    with patch(
        f"{ROUTER}.{function}",
        side_effect=ProjectNotFoundError("Project not found."),
    ):
        response = getattr(client, method)(url, **kwargs)

    assert response.status_code == 404


def test_malformed_project_id_returns_422(client):
    response = client.get("/api/v1/projects/not-a-uuid")

    assert response.status_code == 422


def test_update_project(client):
    project = make_project(name="Renamed")

    with patch(f"{ROUTER}.update_project", return_value=project) as update:
        response = client.patch(
            f"/api/v1/projects/{project.id}",
            json={"name": "Renamed"},
        )

    assert response.status_code == 200
    assert response.json()["name"] == "Renamed"
    data = update.call_args.args[2]
    assert data.model_dump(exclude_unset=True) == {"name": "Renamed"}


def test_update_project_rejects_unknown_fields(client):
    with patch(f"{ROUTER}.update_project") as update:
        response = client.patch(
            f"/api/v1/projects/{uuid.uuid4()}",
            json={"titel": "typo"},
        )

    assert response.status_code == 422
    update.assert_not_called()


def test_update_project_slug_conflict_returns_409(client):
    with patch(
        f"{ROUTER}.update_project",
        side_effect=ProjectSlugConflictError("taken"),
    ):
        response = client.patch(
            f"/api/v1/projects/{uuid.uuid4()}",
            json={"slug": "taken"},
        )

    assert response.status_code == 409


def test_summary(client):
    project = make_project()
    summary = {
        "project": project,
        "dataset_count": 2,
        "dataset_version_count": 3,
        "example_count": 40,
        "experiment_count": 3,
        "experiments_by_status": {"completed": 2, "running": 1},
        "active_experiment_count": 1,
    }

    with patch(f"{ROUTER}.get_project_summary", return_value=summary):
        response = client.get(f"/api/v1/projects/{project.id}/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["project"]["id"] == str(project.id)
    assert body["active_experiment_count"] == 1


def test_delete_project(client, current_user):
    project_id = uuid.uuid4()

    with patch(f"{ROUTER}.delete_project") as delete:
        response = client.delete(f"/api/v1/projects/{project_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert delete.call_args.kwargs == {
        "owner_id": current_user.id,
        "force": False,
    }


def test_delete_project_with_force(client, current_user):
    with patch(f"{ROUTER}.delete_project") as delete:
        response = client.delete(
            f"/api/v1/projects/{uuid.uuid4()}?force=true"
        )

    assert response.status_code == 204
    assert delete.call_args.kwargs == {
        "owner_id": current_user.id,
        "force": True,
    }


@pytest.mark.parametrize(
    "error",
    [
        ProjectNotEmptyError(dataset_count=1, experiment_count=2),
        ProjectHasActiveExperimentsError(active_experiment_count=1),
    ],
)
def test_delete_conflicts_return_409(client, error):
    with patch(f"{ROUTER}.delete_project", side_effect=error):
        response = client.delete(f"/api/v1/projects/{uuid.uuid4()}")

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": error.code,
        "message": str(error),
        "details": error.details,
    }


def test_requests_without_authentication_are_rejected():
    # No `authenticated` fixture: the real dependency runs.
    app.dependency_overrides[get_db] = lambda: MagicMock()

    try:
        response = TestClient(app).get("/api/v1/projects")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_service_calls_are_scoped_to_the_current_user(client, current_user):
    project = make_project()

    with patch(f"{ROUTER}.get_project", return_value=project) as get:
        client.get(f"/api/v1/projects/{project.id}")

    assert get.call_args.kwargs == {"owner_id": current_user.id}
