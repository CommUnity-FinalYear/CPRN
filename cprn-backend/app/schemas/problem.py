from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, Literal
from datetime import datetime
from .user import PublicUserResponse

# Categories offered by the UI (also enforced by the API on create/update).
Category = Literal[
    "healthcare", "education", "fintech", "b2b services",
    "technology", "design", "science", "marketing", "lifestyle",
]
ProjectType = Literal["paid", "open_source"]


class ProblemCreate(BaseModel):
    """Strict input schema. `moderation_status` is intentionally NOT accepted from clients – it is set only by
    the moderation service."""
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=10, max_length=5000)
    details: Optional[str] = Field(default=None, max_length=20000)
    category: Category
    project_type: ProjectType
    timeline: Optional[str] = Field(default=None, max_length=100)
    image_url: Optional[str] = Field(default=None, max_length=255)
    document_url: Optional[str] = Field(default=None, max_length=500)


class ProblemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, min_length=10, max_length=5000)
    details: Optional[str] = Field(default=None, max_length=20000)
    category: Optional[Category] = None
    project_type: Optional[ProjectType] = None
    timeline: Optional[str] = Field(default=None, max_length=100)
    image_url: Optional[str] = Field(default=None, max_length=255)
    document_url: Optional[str] = Field(default=None, max_length=500)


class ProblemStatsResponse(BaseModel):
    likes: int
    comments: int
    views: int

    model_config = ConfigDict(from_attributes=True)


class ProblemResponse(BaseModel):
    """Lenient output schema – must be able to serialise legacy rows (e.g. old seed data)."""
    id: int
    user_id: int
    title: str
    description: str
    details: Optional[str] = None
    category: str
    project_type: str
    timeline: Optional[str] = None
    image_url: Optional[str] = None
    document_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    moderation_status: str = "approved"
    liked_by_me: bool = False

    author: PublicUserResponse
    stats: Optional[ProblemStatsResponse] = None

    model_config = ConfigDict(from_attributes=True)
