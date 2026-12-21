"""CORS: the browser frontend may call the API; other origins may not."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.main import app


client = TestClient(app)

ALLOWED = settings.cors_origins[0]
OTHER = "http://evil.example.com"


def preflight(origin: str, method: str = "POST"):
    return client.options(
        "/api/v1/projects",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        },
    )


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_preflight_from_frontend_is_allowed(method):
    response = preflight(ALLOWED, method)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert method in response.headers["access-control-allow-methods"]


def test_preflight_from_unknown_origin_is_rejected():
    response = preflight(OTHER)

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_response_allows_frontend_and_exposes_total_count():
    response = client.get("/api/v1/health/live", headers={"Origin": ALLOWED})

    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert "X-Total-Count" in response.headers[
        "access-control-expose-headers"
    ]


def test_response_to_unknown_origin_has_no_cors_headers():
    response = client.get("/api/v1/health/live", headers={"Origin": OTHER})

    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_are_read_from_a_comma_separated_variable(
    monkeypatch,
):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        " http://localhost:3000/ , https://app.example.com,,",
    )

    assert Settings().cors_origins == [
        "http://localhost:3000",
        "https://app.example.com",
    ]
