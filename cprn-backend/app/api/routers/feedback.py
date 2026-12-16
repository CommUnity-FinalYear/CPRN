from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.database import get_db
from app.dependencies.auth import get_current_active_user
from app.models import User
from app.schemas.admin import FeedbackCreate, FeedbackResponse
from app.services import admin_service

router = APIRouter(prefix="/feedback", tags=["Feedback"])

SUS_ITEMS = [
    "I think that I would like to use this system frequently.",
    "I found the system unnecessarily complex.",
    "I thought the system was easy to use.",
    "I think that I would need the support of a technical person to be able to use this system.",
    "I found the various functions in this system were well integrated.",
    "I thought there was too much inconsistency in this system.",
    "I would imagine that most people would learn to use this system very quickly.",
    "I found the system very cumbersome to use.",
    "I felt very confident using the system.",
    "I needed to learn a lot of things before I could get going with this system.",
]


@router.get("/questionnaire")
async def questionnaire():
    """The System Usability Scale items (Brooke, 1996) in standard order, answered 1 (strongly disagree) to 5."""
    return {"scale": "SUS", "min": 1, "max": 5, "items": SUS_ITEMS}


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit("feedback", 10, 3600))])
async def submit_feedback(data: FeedbackCreate, user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    """One questionnaire response per user per round."""
    return await admin_service.submit_feedback(db, user, data)
