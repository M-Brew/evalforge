import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.config import DEVELOPMENT_JWT_SECRET, Settings, settings
from app.core.exceptions import AuthenticationError
from app.core.tokens import create_access_token, decode_access_token


def test_token_round_trip():
    subject = str(uuid.uuid4())

    claims = decode_access_token(create_access_token(subject))

    assert claims["sub"] == subject
    assert claims["type"] == "access"
    assert claims["exp"] > claims["iat"]


def test_expired_token():
    token = create_access_token("x", expires_delta=timedelta(seconds=-1))

    with pytest.raises(AuthenticationError) as exc_info:
        decode_access_token(token)

    assert exc_info.value.code == "TOKEN_EXPIRED"


def test_token_signed_with_another_key():
    token = jwt.encode(
        {"sub": "x", "type": "access", "iat": 0, "exp": 9999999999},
        "another-key-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )

    with pytest.raises(AuthenticationError) as exc_info:
        decode_access_token(token)

    assert exc_info.value.code == "INVALID_TOKEN"


def test_unsigned_token_is_rejected():
    # alg "none": the algorithm in a token's header is never trusted.
    token = jwt.encode(
        {"sub": "x", "type": "access", "iat": 0, "exp": 9999999999},
        None,
        algorithm="none",
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token)


def test_token_of_another_type_is_rejected():
    token = jwt.encode(
        {"sub": "x", "type": "refresh", "iat": 0, "exp": 9999999999},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token)


def test_production_rejects_the_development_secret():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            debug=False,
            jwt_secret_key=DEVELOPMENT_JWT_SECRET,
            auth_cookie_secure=True,
        )


def test_production_rejects_a_short_secret():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            debug=False,
            jwt_secret_key="short",
            auth_cookie_secure=True,
        )


def test_production_requires_secure_cookies():
    with pytest.raises(ValueError, match="AUTH_COOKIE_SECURE"):
        Settings(
            app_env="production",
            debug=False,
            jwt_secret_key="x" * 48,
            auth_cookie_secure=False,
        )


def test_valid_production_settings():
    configured = Settings(
        app_env="production",
        debug=False,
        jwt_secret_key="x" * 48,
        auth_cookie_secure=True,
    )

    assert configured.is_production


def test_production_rejects_debug_mode():
    with pytest.raises(ValueError, match="DEBUG"):
        Settings(
            app_env="production",
            debug=True,
            jwt_secret_key="x" * 48,
            auth_cookie_secure=True,
        )


def test_production_rejects_the_example_placeholder_secret():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            debug=False,
            jwt_secret_key="replace-with-a-long-random-secret",
            auth_cookie_secure=True,
        )
