from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import datetime
from .user import UserResponse

class ProblemBase(BaseModel):
    title: str
    description: str
    details: Optional[str] = None
    category: str
    project_type: str
    timeline: Optional[str] = None
    image_url: Optional[str] = None
    document_url: Optional[str] = None

class ProblemCreate(ProblemBase):
    pass

class ProblemUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    details: Optional[str] = None
    category: Optional[str] = None
    project_type: Optional[str] = None
    timeline: Optional[str] = None
    image_url: Optional[str] = None
    document_url: Optional[str] = None

class ProblemStatsResponse(BaseModel):
    likes: int
    comments: int
    views: int
    
    model_config = ConfigDict(from_attributes=True)

class ProblemResponse(ProblemBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    author: UserResponse
    stats: Optional[ProblemStatsResponse] = None

    model_config = ConfigDict(from_attributes=True)
