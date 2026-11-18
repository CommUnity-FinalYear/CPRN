from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import datetime

RoleName = Literal["community", "student", "expert", "admin"]


class RoleUpdate(BaseModel):
    role: RoleName


class AdminUserResponse(BaseModel):
    """Administrator view of a user (includes e-mail, which is never shown to other users)."""
    id: int
    name: str
    email: str
    role: str
    poster_type: str
    is_email_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class FeedbackCreate(BaseModel):
    # ten System Usability Scale items, 1 (strongly disagree) .. 5 (strongly agree), in the standard SUS order
    sus_answers: list[int] = Field(min_length=10, max_length=10)
    would_use_again: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)
    round: str = Field(default="pilot-1", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")


class FeedbackResponse(BaseModel):
    id: int
    round: str
    sus_score: float
    would_use_again: int
    created_at: datetime

    model_config = {"from_attributes": True}
