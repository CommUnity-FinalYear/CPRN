from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from app.schemas.user import PublicUserResponse


class CommentBase(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class CommentCreate(CommentBase):
    pass


class CommentResponse(CommentBase):
    id: int
    problem_id: int
    author_id: int
    created_at: datetime
    updated_at: datetime
    moderation_status: str = "approved"
    author: PublicUserResponse

    model_config = ConfigDict(from_attributes=True)
