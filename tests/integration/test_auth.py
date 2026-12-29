"""
Authentication and project-level authorization, end to end:
real tokens, real password hashes, real ownership queries.
"""

import uuid
from datetime import timedelta

import pytest

from app.core.config import settings
from app.core.tokens import create_access_token
from tests.integration.conftest import PASSWORD, login

AUTH = "/api/v1/auth"


# --- Registration and login ------------------------------------------


def test_register_login_and_me(api, created):
    email = f"New.User-{uuid.uuid4().hex[:8]}@Example.com"

    registered = api.post(
        f"{AUTH}/register",
        json={"email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    body = registered.json()
    created.user_ids.append(uuid.UUID(body["id"]))
    # Emails are stored lower-cased; the hash is never returned.
    assert body["email"] == email.lower()
    assert "password_hash" not in body

    logged_in = api.post(
        f"{AUTH}/login",
        json={"email": email.upper(), "password": PASSWORD},
    )
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]

    # The browser gets an HTTP-only cookie.
    cookie = logged_in.headers["set-cookie"]
    assert settings.auth_cookie_name in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie

    me = api.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email.lower()


def test_duplicate_email_is_rejected(api, make_user):
    user = make_user()

    response = api.post(
        f"{AUTH}/register",
        json={"email": user.email, "password": PASSWORD},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_short_password_is_rejected_without_echoing_it(api):
    response = api.post(
        f"{AUTH}/register",
        json={"email": "short@example.com", "password": "secret1"},
    )

    assert response.status_code == 422
    assert "secret1" not in response.text


@pytest.mark.parametrize("case", ["wrong_password", "unknown_email", "inactive"])
def test_failed_logins_look_the_same(api, make_user, case):
    if case == "unknown_email":
        email, password = f"nobody-{uuid.uuid4().hex}@example.com", PASSWORD
    else:
        user = make_user(active=(case != "inactive"))
        email = user.email
        password = "not the password" if case == "wrong_password" else PASSWORD

    response = api.post(
        f"{AUTH}/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "INVALID_CREDENTIALS",
            "message": "Invalid email or password.",
        }
    }


# --- Token checks ----------------------------------------------------


def test_no_token_is_rejected(api):
    response = api.get("/api/v1/projects")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_token_is_rejected(api):
    response = api.get(
        "/api/v1/projects",
        headers={"Authorization": "Bearer not-a-jwt"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_expired_token_is_rejected(api, make_user):
    user = make_user()
    token = create_access_token(
        str(user.id),
        expires_delta=timedelta(minutes=-1),
    )

    response = api.get(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_token_of_a_deactivated_user_is_rejected(api, db, make_user):
    user = make_user()
    headers = login(api, user)

    user.is_active = False
    db.commit()

    response = api.get("/api/v1/projects", headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "ACCOUNT_UNAVAILABLE"


# --- Cookie sessions and CSRF ----------------------------------------


def test_cookie_session_needs_the_csrf_header_for_writes(api, make_user):
    user = make_user()
    api.post(f"{AUTH}/login", json={"email": user.email, "password": PASSWORD})

    # Reads work with the cookie alone.
    assert api.get("/api/v1/projects").status_code == 200

    # A write without the header is what a cross-site form would
    # send, and is refused.
    refused = api.post("/api/v1/projects", json={"name": "Forged"})
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "CSRF_HEADER_MISSING"

    allowed = api.post(
        "/api/v1/projects",
        json={"name": "Genuine"},
        headers={"X-EvalForge-CSRF": "1"},
    )
    assert allowed.status_code == 201

    api.cookies.clear()


def test_logout_clears_the_cookie(api, make_user):
    user = make_user()
    api.post(f"{AUTH}/login", json={"email": user.email, "password": PASSWORD})

    response = api.post(f"{AUTH}/logout", headers={"X-EvalForge-CSRF": "1"})

    assert response.status_code == 204
    assert api.get(f"{AUTH}/me").status_code == 401


# --- Resource authorization ------------------------------------------


def test_created_project_belongs_to_the_user(api, make_user):
    user = make_user()
    headers = login(api, user)

    response = api.post("/api/v1/projects", json={"name": "Mine"}, headers=headers)

    assert response.status_code == 201
    project_id = response.json()["id"]
    assert api.get(f"/api/v1/projects/{project_id}", headers=headers).status_code == 200


def test_another_users_resources_are_not_found(
    api,
    db,
    make_user,
    make_project,
    make_version,
    make_experiment,
):
    owner = make_user()
    project = make_project(owner)
    version = make_version(project)
    experiment = make_experiment(project, version)
    other = make_experiment(project, version)

    from app.models.entities import ExperimentResult

    result = ExperimentResult(
        experiment_id=experiment.id,
        dataset_example_id=version.examples[0].id,
        status="completed",
    )
    db.add(result)
    db.commit()

    stranger = login(api, make_user())
    dataset_id = version.dataset_id

    requests = [
        ("get", f"/api/v1/projects/{project.id}", None),
        ("get", f"/api/v1/projects/by-slug/{project.slug}", None),
        ("get", f"/api/v1/projects/{project.id}/summary", None),
        ("patch", f"/api/v1/projects/{project.id}", {"name": "Mine now"}),
        ("delete", f"/api/v1/projects/{project.id}?force=true", None),
        ("get", f"/api/v1/datasets?project_id={project.id}", None),
        ("post", "/api/v1/datasets", {"project_id": str(project.id), "name": "x"}),
        ("get", f"/api/v1/datasets/{dataset_id}", None),
        ("delete", f"/api/v1/datasets/{dataset_id}", None),
        ("get", f"/api/v1/datasets/{dataset_id}/versions", None),
        ("get", f"/api/v1/datasets/{dataset_id}/versions/{version.id}/examples", None),
        ("get", f"/api/v1/experiments?project_id={project.id}", None),
        ("get", f"/api/v1/experiments/{experiment.id}", None),
        ("delete", f"/api/v1/experiments/{experiment.id}", None),
        ("post", f"/api/v1/experiments/{experiment.id}/run", None),
        ("get", f"/api/v1/experiments/{experiment.id}/results", None),
        ("get", f"/api/v1/experiments/{experiment.id}/results/detailed", None),
        ("get", f"/api/v1/experiments/{experiment.id}/progress", None),
        ("get", f"/api/v1/experiments/results/{result.id}/evaluations", None),
        (
            "post",
            "/api/v1/experiments/comparisons",
            {
                "baseline_experiment_id": str(experiment.id),
                "candidate_experiment_id": str(other.id),
            },
        ),
        (
            "post",
            "/api/v1/experiments",
            {
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "name": "x",
                "model_provider": "openai",
                "model_name": "gpt",
                "prompt_template": "{{ question }}",
                "evaluators": [{"name": "exact_match"}],
            },
        ),
    ]

    for method, url, body in requests:
        kwargs = {"headers": stranger}
        if body is not None:
            kwargs["json"] = body

        response = getattr(api, method)(url, **kwargs)

        assert response.status_code == 404, (method, url, response.text)

    # Nothing changed.
    db.expire_all()
    assert experiment.status == "pending"
    assert project.name.startswith("P ")


def test_import_into_another_users_dataset_is_not_found(
    api,
    make_user,
    make_project,
    make_version,
):
    version = make_version(make_project(make_user()))
    stranger = login(api, make_user())

    response = api.post(
        f"/api/v1/datasets/{version.dataset_id}/versions/import",
        files={"file": ("data.jsonl", b'{"input": {"q": "x"}}\n')},
        headers=stranger,
    )

    assert response.status_code == 404
