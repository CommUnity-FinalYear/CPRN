from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import List
from .user import PublicUserResponse


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class TeamMemberAdd(BaseModel):
    user_id: int


class TeamMemberResponse(BaseModel):
    user: PublicUserResponse
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TeamResponse(BaseModel):
    id: int
    name: str
    leader_id: int
    created_at: datetime
    members: List[TeamMemberResponse] = []

    model_config = ConfigDict(from_attributes=True)
