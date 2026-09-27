from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import List, Optional
from app.schemas.user import UserResponse


class DirectMessageBase(BaseModel):
    content: str


class DirectMessageCreate(DirectMessageBase):
    pass


class DirectMessageResponse(DirectMessageBase):
    id: int
    conversation_id: int
    sender_id: int
    is_read: bool
    created_at: datetime
    sender: UserResponse

    model_config = ConfigDict(from_attributes=True)


class DirectConversationResponse(BaseModel):
    id: int
    user_a_id: int
    user_b_id: int
    last_message_at: Optional[datetime] = None
    created_at: datetime
    user_a: UserResponse
    user_b: UserResponse
    last_message: Optional[DirectMessageResponse] = None
    unread_count: int = 0

    model_config = ConfigDict(from_attributes=True)
