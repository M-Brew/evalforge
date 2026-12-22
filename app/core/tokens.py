"""Short-lived JWT access tokens."""

from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import settings
from app.core.exceptions import AuthenticationError

TOKEN_TYPE = "access"


def create_access_token(
    subject: str,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(timezone.utc)

    expires_at = now + (
        expires_delta
        or timedelta(minutes=settings.access_token_expire_minutes)
    )

    payload = {
        "sub": subject,
        "type": TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict:
    """
    The token's claims. Raises AuthenticationError if the token
    is malformed, has a bad signature, has expired or is not an
    access token.
    """

    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            # A fixed list: the algorithm in the token's header is
            # never trusted on its own.
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )

    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError(
            "The access token has expired.",
            code="TOKEN_EXPIRED",
        ) from exc

    except jwt.PyJWTError as exc:
        raise AuthenticationError(
            "The access token is invalid.",
            code="INVALID_TOKEN",
        ) from exc

    if claims.get("type") != TOKEN_TYPE:
        raise AuthenticationError(
            "The access token is invalid.",
            code="INVALID_TOKEN",
        )

    return claims
