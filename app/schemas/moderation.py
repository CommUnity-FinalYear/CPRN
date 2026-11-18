from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Any, List, Literal, Optional
from .user import PublicUserResponse


class ModerationEventResponse(BaseModel):
    id: int
    actor_id: Optional[int] = None
    action: str
    from_status: Optional[str] = None
    to_status: str
    risk_score: Optional[float] = None
    note: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ModerationRecordResponse(BaseModel):
    id: int
    content_type: str
    content_id: int
    author_id: int
    status: str
    risk_score: float
    reasons: List[Any] = []
    content_snapshot: str = ""
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    admin_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    author: PublicUserResponse

    model_config = ConfigDict(from_attributes=True)


class ModerationRecordDetail(ModerationRecordResponse):
    events: List[ModerationEventResponse] = []


class ModerationDecision(BaseModel):
    action: Literal["approve", "reject", "request_changes"]
    note: Optional[str] = Field(default=None, max_length=2000)


class MyModerationStatus(BaseModel):
    """What an author is allowed to see about the moderation of their own content."""
    content_type: str
    content_id: int
    status: str
    admin_note: Optional[str] = None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
