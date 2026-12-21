import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=2, max_length=120),
    ]
    language: Literal["en", "es"] = "en"


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: Annotated[
        str,
        StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$"),
    ]


class ResendVerificationRequest(BaseModel):
    email: EmailStr
    language: Literal["en", "es"] = "en"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_demo: bool
    is_email_verified: bool = True
    created_at: datetime


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AuthResponse(TokenPair):
    user: UserRead


class RegisterResponse(BaseModel):
    user: UserRead
    verification_required: bool = False
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str
