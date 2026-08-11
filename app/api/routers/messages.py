from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.database import get_db
from app.schemas.message import MessageThreadResponse, MessageResponse, MessageCreate, ProposalCreate
from app.services import message_service
from app.dependencies.auth import get_current_active_user
from app.models import User

router = APIRouter(prefix="/messages", tags=["Messages"])

@router.get("/threads", response_model=List[MessageThreadResponse])
async def list_threads(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await message_service.get_user_threads(db, current_user.id)

@router.get("/threads/{thread_id}", response_model=MessageThreadResponse)
async def get_thread(
    thread_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await message_service.get_thread(db, thread_id, current_user.id)

@router.post("/proposals", response_model=MessageThreadResponse)
async def create_proposal(
    proposal_in: ProposalCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await message_service.create_proposal(db, proposal_in, current_user.id)

@router.post("/threads/{thread_id}/messages", response_model=MessageResponse)
async def send_message(
    thread_id: int,
    message_in: MessageCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await message_service.add_message(db, thread_id, message_in, current_user.id)
