from datetime import datetime

from pydantic import EmailStr, Field

from bookbeau.models.user import UserRole
from bookbeau.schemas.base import APIModel


class UserCreate(APIModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)


class UserLogin(APIModel):
    email: EmailStr
    password: str


class UserPublic(APIModel):
    """What anyone can see about a staff member (no email)."""

    id: int
    salon_id: int
    display_name: str
    role: UserRole


class UserRead(UserPublic):
    email: str
    created_at: datetime


class AuthResponse(APIModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
