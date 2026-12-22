from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
)
from app.core.security import (
    hash_password,
    verify_password,
    verify_password_against_dummy,
)
from app.models.entities import Project, User


class EmailAlreadyRegisteredError(ConflictError):
    code = "EMAIL_ALREADY_REGISTERED"


class InvalidCredentialsError(AuthenticationError):
    code = "INVALID_CREDENTIALS"


class UserNotFoundError(NotFoundError):
    code = "USER_NOT_FOUND"


def normalise_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User).where(User.email == normalise_email(email))
    )


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    is_active: bool = True,
) -> User:
    user = User(
        email=normalise_email(email),
        password_hash=hash_password(password),
        is_active=is_active,
    )

    db.add(user)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        raise EmailAlreadyRegisteredError(
            "An account with this email already exists."
        ) from exc

    db.refresh(user)

    return user


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
) -> User:
    """
    The user with these credentials.

    An unknown email, a wrong password and an inactive account
    all give the same error, so a login attempt does not reveal
    which emails have accounts or which are disabled.
    """

    user = get_user_by_email(db, email)

    if user is None:
        verify_password_against_dummy(password)
        raise InvalidCredentialsError("Invalid email or password.")

    if not verify_password(password, user.password_hash):
        raise InvalidCredentialsError("Invalid email or password.")

    if not user.is_active:
        raise InvalidCredentialsError("Invalid email or password.")

    return user


def get_active_user(db: Session, user_id: UUID) -> User:
    """The user a valid token names, if they are still active."""

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        # Deleted or disabled after the token was issued.
        raise AuthenticationError(
            "The account is not available.",
            code="ACCOUNT_UNAVAILABLE",
        )

    return user


def transfer_projects(
    db: Session,
    *,
    from_email: str,
    to_email: str,
) -> int:
    """
    Give every project of one user to another. Used to claim the
    projects the ownership migration assigned to its placeholder
    user. Returns the number of projects moved.
    """

    source = get_user_by_email(db, from_email)
    target = get_user_by_email(db, to_email)

    if source is None:
        raise UserNotFoundError(f"No user with email {from_email}.")

    if target is None:
        raise UserNotFoundError(f"No user with email {to_email}.")

    try:
        result = db.execute(
            update(Project)
            .where(Project.owner_id == source.id)
            .values(owner_id=target.id)
        )
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        raise ConflictError(
            "The target user already has a project with the same "
            "slug as one being transferred. Rename one first."
        ) from exc

    return result.rowcount
