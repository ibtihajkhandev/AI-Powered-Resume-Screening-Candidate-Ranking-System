from typing import Literal

from pydantic import BaseModel, EmailStr, Field

UserRole = Literal["recruiter", "candidate"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ProfileResponse(BaseModel):
    id: str
    email: EmailStr | None
    role: UserRole


class AuthResponse(BaseModel):
    user: ProfileResponse
    access_token: str | None
    refresh_token: str | None
    expires_in: int | None
    token_type: str | None
