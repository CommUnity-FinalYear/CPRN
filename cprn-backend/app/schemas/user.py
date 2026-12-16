from pydantic import BaseModel, EmailStr, ConfigDict, Field, field_validator
from typing import Optional, Literal
from datetime import datetime

PosterType = Literal["individual", "organization"]


class UserBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    poster_type: PosterType
    org_name: Optional[str] = Field(default=None, max_length=255)
    avatar_url: Optional[str] = Field(default=None, max_length=255)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)
    # Only these two roles can be chosen at sign-up. Experts and admins are granted by an administrator.
    role: Literal["community", "student"] = "community"

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class UserUpdate(BaseModel):
    """Fields a user may change about themselves. `role`, `email` and verification flags are deliberately absent;
    unknown fields are ignored by pydantic, so sending `role` has no effect."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    org_name: Optional[str] = Field(default=None, max_length=255)
    avatar_url: Optional[str] = Field(default=None, max_length=255)
    poster_type: Optional[PosterType] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class PublicUserResponse(BaseModel):
    """What other people may see about a user. Contains NO e-mail address or account metadata."""
    id: int
    name: str
    poster_type: str
    org_name: Optional[str] = None
    avatar_url: Optional[str] = None
    role: str = "community"
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserResponse(BaseModel):
    """The signed-in user's own account (returned only by /auth/*, /users/me).
    Output schema: it does not re-validate stored values (a legacy e-mail/poster_type must never cause a 500)."""
    id: int
    name: str
    email: str
    poster_type: str
    org_name: Optional[str] = None
    avatar_url: Optional[str] = None
    role: str = "community"
    auth_provider: Optional[str] = None
    is_email_verified: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
