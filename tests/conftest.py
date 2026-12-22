import uuid
from datetime import datetime, timezone

import pytest

from app.api.dependencies import get_current_user
from app.main import app
from app.models.entities import User


@pytest.fixture
def current_user() -> User:
    """The user API tests act as."""

    return User(
        id=uuid.uuid4(),
        email="owner@example.com",
        password_hash="unused",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def authenticated(current_user):
    """
    Authenticate every request as ``current_user``, bypassing
    token checks. Authentication itself is tested in
    tests/auth.
    """

    app.dependency_overrides[get_current_user] = lambda: current_user

    yield current_user

    app.dependency_overrides.pop(get_current_user, None)
