from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import and_, or_, func
from fastapi import HTTPException
from app.models import DirectConversation, DirectMessage
from app.schemas.dm import DirectMessageCreate
from typing import List
from datetime import datetime, timezone


async def get_or_create_conversation(db: AsyncSession, user_a_id: int, user_b_id: int) -> DirectConversation:
    """Get or create a DM conversation between two users. Always store with lower id as user_a."""
    if user_a_id == user_b_id:
        raise HTTPException(status_code=400, detail="Cannot message yourself")
        
    a, b = min(user_a_id, user_b_id), max(user_a_id, user_b_id)

    result = await db.execute(
        select(DirectConversation)
        .options(
            selectinload(DirectConversation.user_a),
            selectinload(DirectConversation.user_b),
        )
        .where(DirectConversation.user_a_id == a, DirectConversation.user_b_id == b)
    )
    conv = result.scalars().first()

    if not conv:
        conv = DirectConversation(user_a_id=a, user_b_id=b)
        db.add(conv)
        await db.flush()
        await db.commit()
        result = await db.execute(
            select(DirectConversation)
            .options(
                selectinload(DirectConversation.user_a),
                selectinload(DirectConversation.user_b),
            )
            .where(DirectConversation.id == conv.id)
        )
        conv = result.scalars().first()

    return conv


async def get_my_conversations(db: AsyncSession, user_id: int) -> List[DirectConversation]:
    """Return all conversations for a user, ordered by last_message_at."""
    result = await db.execute(
        select(DirectConversation)
        .options(
            selectinload(DirectConversation.user_a),
            selectinload(DirectConversation.user_b),
            selectinload(DirectConversation.direct_messages).selectinload(DirectMessage.sender),
        )
        .where(
            and_(
                or_(DirectConversation.user_a_id == user_id, DirectConversation.user_b_id == user_id),
                DirectConversation.user_a_id != DirectConversation.user_b_id
            )
        )
        .order_by(DirectConversation.last_message_at.desc().nullslast())
    )
    return result.scalars().all()



async def get_conversation_messages(db: AsyncSession, conversation_id: int, user_id: int) -> List[DirectMessage]:
    """Get all messages in a conversation and mark them as read."""
    result = await db.execute(
        select(DirectConversation).where(DirectConversation.id == conversation_id)
    )
    conv = result.scalars().first()
    if not conv or (conv.user_a_id != user_id and conv.user_b_id != user_id):
        raise HTTPException(status_code=403, detail="Not part of this conversation")

    # Mark all messages by the other user as read
    await db.execute(
        DirectMessage.__table__.update()
        .where(
            and_(
                DirectMessage.conversation_id == conversation_id,
                DirectMessage.sender_id != user_id,
                DirectMessage.is_read == False,  # noqa
            )
        )
        .values(is_read=True)
    )
    await db.commit()

    result = await db.execute(
        select(DirectMessage)
        .options(selectinload(DirectMessage.sender))
        .where(DirectMessage.conversation_id == conversation_id)
        .order_by(DirectMessage.created_at.asc())
    )
    return result.scalars().all()


async def send_message(db: AsyncSession, conversation_id: int, sender_id: int, msg_in: DirectMessageCreate) -> DirectMessage:
    """Send a DM to a conversation."""
    result = await db.execute(
        select(DirectConversation).where(DirectConversation.id == conversation_id)
    )
    conv = result.scalars().first()
    if not conv or (conv.user_a_id != sender_id and conv.user_b_id != sender_id):
        raise HTTPException(status_code=403, detail="Not part of this conversation")

    msg = DirectMessage(conversation_id=conversation_id, sender_id=sender_id, content=msg_in.content)
    db.add(msg)
    conv.last_message_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(msg)

    result = await db.execute(
        select(DirectMessage).options(selectinload(DirectMessage.sender)).where(DirectMessage.id == msg.id)
    )
    return result.scalars().first()


async def get_unread_count(db: AsyncSession, user_id: int) -> int:
    result = await db.execute(
        select(func.count(DirectMessage.id))
        .join(DirectConversation)
        .where(
            or_(DirectConversation.user_a_id == user_id, DirectConversation.user_b_id == user_id),
            DirectMessage.sender_id != user_id,
            DirectMessage.is_read == False,  # noqa
        )
    )
    return result.scalar() or 0
