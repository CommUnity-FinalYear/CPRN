from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import List, Literal, Optional
from .user import PublicUserResponse

Score = Field(ge=1, le=5)


class ProposalCreate(BaseModel):
    problem_id: int
    team_id: int
    title: str = Field(min_length=3, max_length=255)
    summary: str = Field(min_length=20, max_length=3000)
    approach: str = Field(min_length=20, max_length=10000)
    timeline: Optional[str] = Field(default=None, max_length=100)
    budget: Optional[float] = Field(default=None, ge=0, le=1e9)
    document_url: Optional[str] = Field(default=None, max_length=500)


class ProposalUpdate(BaseModel):
    """Revision of a submitted / change-requested proposal. Increments `revision` and re-enters expert review."""
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    summary: Optional[str] = Field(default=None, min_length=20, max_length=3000)
    approach: Optional[str] = Field(default=None, min_length=20, max_length=10000)
    timeline: Optional[str] = Field(default=None, max_length=100)
    budget: Optional[float] = Field(default=None, ge=0, le=1e9)
    document_url: Optional[str] = Field(default=None, max_length=500)


class ReviewCreate(BaseModel):
    decision: Literal["approve", "reject", "request_changes"]
    feasibility: int = Score
    technical_quality: int = Score
    impact: int = Score
    implementation: int = Score
    feedback: str = Field(min_length=10, max_length=5000)


class ReviewResponse(BaseModel):
    id: int
    proposal_id: int
    proposal_revision: int
    decision: str
    feasibility: int
    technical_quality: int
    impact: int
    implementation: int
    overall_score: float
    feedback: str
    created_at: datetime
    reviewer: PublicUserResponse

    model_config = ConfigDict(from_attributes=True)


class ProposalTeamSummary(BaseModel):
    id: int
    name: str
    leader_id: int

    model_config = ConfigDict(from_attributes=True)


class ProposalProblemSummary(BaseModel):
    id: int
    title: str
    category: str
    user_id: int

    model_config = ConfigDict(from_attributes=True)


class ProposalResponse(BaseModel):
    id: int
    problem_id: int
    team_id: int
    title: str
    summary: str
    approach: str
    timeline: Optional[str] = None
    budget: Optional[float] = None
    document_url: Optional[str] = None
    status: str
    moderation_status: str
    revision: int
    created_at: datetime
    updated_at: datetime

    submitter: PublicUserResponse
    team: ProposalTeamSummary
    problem: ProposalProblemSummary
    reviews: List[ReviewResponse] = []

    model_config = ConfigDict(from_attributes=True)
