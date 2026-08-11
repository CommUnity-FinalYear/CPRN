from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import datetime
from .user import UserResponse
from .problem import ProblemResponse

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
    
    sender: UserResponse
    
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
    applicant: UserResponse
    author: UserResponse
    messages: List[MessageResponse] = []
    
    model_config = ConfigDict(from_attributes=True)
