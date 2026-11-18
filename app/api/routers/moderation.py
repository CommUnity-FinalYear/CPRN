from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies.auth import get_current_active_user
from app.models import User
from app.schemas.moderation import MyModerationStatus
from app.services import moderation_service

router = APIRouter(prefix="/moderation", tags=["Moderation"])


@router.get("/mine", response_model=List[MyModerationStatus])
async def my_moderation_status(user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    """The caller's own content that is held / rejected / sent back for changes, with the administrator's note.
    (Risk scores and detector reasons are not disclosed to authors.)"""
    return await moderation_service.my_statuses(db, user.id)
