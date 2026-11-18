from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import List, Optional
from app.schemas.user import PublicUserResponse


class DirectMessageBase(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class DirectMessageCreate(DirectMessageBase):
    pass


class DirectMessageResponse(DirectMessageBase):
    id: int
    conversation_id: int
    sender_id: int
    is_read: bool
    created_at: datetime
    sender: PublicUserResponse

    model_config = ConfigDict(from_attributes=True)


class DirectConversationResponse(BaseModel):
    id: int
    user_a_id: int
    user_b_id: int
    last_message_at: Optional[datetime] = None
    created_at: datetime
    user_a: PublicUserResponse
    user_b: PublicUserResponse
    last_message: Optional[DirectMessageResponse] = None
    unread_count: int = 0

    model_config = ConfigDict(from_attributes=True)
