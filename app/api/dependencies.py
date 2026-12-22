"""
Shared FastAPI dependencies: the database session and the
authenticated user.
"""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.tokens import decode_access_token
from app.db.session import get_db
from app.models.entities import User
from app.services.user_service import get_active_user

DbSession = Annotated[Session, Depends(get_db)]

# Sent by the dashboard with every request. A cross-site page
# cannot add a custom header without a CORS preflight, which the
# API refuses for unknown origins, so requiring it on unsafe
# requests authenticated by cookie blocks cross-site request
# forgery. Bearer-token requests do not need it: browsers never
# attach those tokens automatically.
CSRF_HEADER = "X-EvalForge-CSRF"

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# auto_error=False: a missing header falls back to the cookie.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> User:
    if credentials is not None:
        token = credentials.credentials

    else:
        token = request.cookies.get(settings.auth_cookie_name)

        if (
            token
            and request.method not in SAFE_METHODS
            and request.headers.get(CSRF_HEADER) != "1"
        ):
            raise PermissionDeniedError(
                f"The {CSRF_HEADER} header is required.",
                code="CSRF_HEADER_MISSING",
            )

    if not token:
        raise AuthenticationError("Authentication is required.")

    claims = decode_access_token(token)

    try:
        user_id = UUID(claims["sub"])
    except (ValueError, TypeError) as exc:
        raise AuthenticationError(
            "The access token is invalid.",
            code="INVALID_TOKEN",
        ) from exc

    return get_active_user(db, user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]
