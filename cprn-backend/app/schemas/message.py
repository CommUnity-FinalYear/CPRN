from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import datetime
from .user import PublicUserResponse
from .problem import ProblemResponse

# NOTE: message threads are the legacy proposal channel. New proposals use /api/proposals (structured, moderated,
# expert-reviewed). Threads remain readable; creating new ones is disabled (see routers/messages.py).


class MessageBase(BaseModel):
    content: str
    document_url: Optional[str] = None
    budget: Optional[float] = None


class MessageCreate(MessageBase):
    pass


class MessageResponse(MessageBase):
    id: int
    thread_id: int
    sender_id: int
    created_at: datetime

    sender: PublicUserResponse

    model_config = ConfigDict(from_attributes=True)


class ProposalCreate(MessageBase):
    problem_id: int


class MessageThreadResponse(BaseModel):
    id: int
    problem_id: int
    applicant_id: int
    author_id: int
    created_at: datetime
    updated_at: datetime

    problem: ProblemResponse
    applicant: PublicUserResponse
    author: PublicUserResponse
    messages: List[MessageResponse] = []

    model_config = ConfigDict(from_attributes=True)
