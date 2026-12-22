from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

PASSWORD_MIN_LENGTH = 8
# Argon2 hashes any length, but an upper bound stops very large
# inputs being hashed on every login attempt.
PASSWORD_MAX_LENGTH = 128


class RegisterRequest(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )


class LoginRequest(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    is_active: bool
    created_at: datetime


class TokenRead(BaseModel):
    """
    Returned on login. Browsers use the HTTP-only cookie set with
    this response; the token is also returned for API clients
    that send it as a Bearer token.
    """

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead
