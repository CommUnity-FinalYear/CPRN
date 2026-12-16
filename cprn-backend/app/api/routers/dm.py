from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.database import get_db
from app.schemas.dm import DirectConversationResponse, DirectMessageResponse, DirectMessageCreate
from app.services import dm_service
from app.dependencies.auth import get_current_active_user
from app.models import User

router = APIRouter(prefix="/messages", tags=["Direct Messages"])


@router.get("/conversations", response_model=List[DirectConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all DM conversations for the current user."""
    conversations = await dm_service.get_my_conversations(db, current_user.id)
    result = []
    for conv in conversations:
        msgs = conv.direct_messages
        last_msg = msgs[-1] if msgs else None
        unread = sum(1 for m in msgs if not m.is_read and m.sender_id != current_user.id)
        result.append(
            DirectConversationResponse(
                **{k: getattr(conv, k) for k in ["id", "user_a_id", "user_b_id", "last_message_at", "created_at", "user_a", "user_b"]},
                last_message=last_msg,
                unread_count=unread,
            )
        )
    return result


@router.post("/conversations/with/{user_id}", response_model=DirectConversationResponse, status_code=status.HTTP_200_OK)
async def get_or_create_conversation(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get or create a 1-to-1 conversation with another user."""
    conv = await dm_service.get_or_create_conversation(db, current_user.id, user_id)
    return DirectConversationResponse(
        **{k: getattr(conv, k) for k in ["id", "user_a_id", "user_b_id", "last_message_at", "created_at", "user_a", "user_b"]},
        last_message=None,
        unread_count=0,
    )


@router.get("/conversations/{conversation_id}/messages", response_model=List[DirectMessageResponse])
async def get_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all messages in a conversation (marks them as read)."""
    return await dm_service.get_conversation_messages(db, conversation_id, current_user.id)


@router.post("/conversations/{conversation_id}/messages", response_model=DirectMessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: int,
    msg_in: DirectMessageCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a message in a conversation."""
    return await dm_service.send_message(db, conversation_id, current_user.id, msg_in)


@router.get("/unread-count")
async def get_unread_count(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get number of unread DMs for the current user."""
    count = await dm_service.get_unread_count(db, current_user.id)
    return {"unread_count": count}
