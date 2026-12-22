from fastapi import APIRouter, Response, status

from app.api.dependencies import CurrentUser, DbSession
from app.core.config import settings
from app.core.exceptions import PermissionDeniedError
from app.core.tokens import create_access_token
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenRead,
    UserRead,
)
from app.services.user_service import authenticate_user, create_user


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path="/",
    )


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register(data: RegisterRequest, db: DbSession):
    if not settings.registration_enabled:
        raise PermissionDeniedError(
            "Registration is disabled.",
            code="REGISTRATION_DISABLED",
        )

    return create_user(db, email=data.email, password=data.password)


@router.post(
    "/login",
    response_model=TokenRead,
)
def login(data: LoginRequest, response: Response, db: DbSession):
    user = authenticate_user(
        db,
        email=data.email,
        password=data.password,
    )

    token = create_access_token(str(user.id))

    _set_auth_cookie(response, token)

    return TokenRead(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout(response: Response):
    """
    Remove the session cookie. The token itself stays valid
    until it expires (tokens are stateless and short-lived).
    """

    response.delete_cookie(
        key=settings.auth_cookie_name,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path="/",
    )
    response.status_code = status.HTTP_204_NO_CONTENT

    return response


@router.get(
    "/me",
    response_model=UserRead,
)
def me(user: CurrentUser):
    return user
