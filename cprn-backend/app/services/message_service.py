from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status
from app.models import MessageThread, Message, Problem
from app.schemas.message import MessageCreate, ProposalCreate
from typing import List

async def get_user_threads(db: AsyncSession, user_id: int) -> List[MessageThread]:
    query = select(MessageThread).options(
        selectinload(MessageThread.problem),
        selectinload(MessageThread.applicant),
        selectinload(MessageThread.author)
    ).where(
        (MessageThread.applicant_id == user_id) | (MessageThread.author_id == user_id)
    )
    result = await db.execute(query)
    return result.scalars().all()

async def get_thread(db: AsyncSession, thread_id: int, user_id: int) -> MessageThread:
    query = select(MessageThread).options(
        selectinload(MessageThread.problem),
        selectinload(MessageThread.applicant),
        selectinload(MessageThread.author),
        selectinload(MessageThread.messages).selectinload(Message.sender)
    ).where(MessageThread.id == thread_id)
    
    result = await db.execute(query)
    thread = result.scalars().first()
    
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
        
    if thread.applicant_id != user_id and thread.author_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this thread")
        
    return thread

async def create_proposal(db: AsyncSession, proposal_in: ProposalCreate, applicant_id: int) -> MessageThread:
    # Get problem to find author
    result = await db.execute(select(Problem).where(Problem.id == proposal_in.problem_id))
    problem = result.scalars().first()
    
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
        
    if problem.user_id == applicant_id:
        raise HTTPException(status_code=400, detail="Cannot submit a proposal to your own problem")
        
    # Check if thread already exists
    existing_thread_query = select(MessageThread).where(
        (MessageThread.problem_id == problem.id) & 
        (MessageThread.applicant_id == applicant_id)
    )
    existing_result = await db.execute(existing_thread_query)
    existing_thread = existing_result.scalars().first()
    
    if existing_thread:
        raise HTTPException(status_code=400, detail="Proposal already submitted for this problem")
        
    # Create thread
    thread = MessageThread(
        problem_id=problem.id,
        applicant_id=applicant_id,
        author_id=problem.user_id
    )
    db.add(thread)
    await db.commit()
    await db.refresh(thread)
    
    # Add initial message
    message = Message(
        thread_id=thread.id,
        sender_id=applicant_id,
        content=proposal_in.content,
        document_url=proposal_in.document_url,
        budget=proposal_in.budget
    )
    db.add(message)
    await db.commit()
    
    return await get_thread(db, thread.id, applicant_id)

async def add_message(db: AsyncSession, thread_id: int, message_in: MessageCreate, sender_id: int) -> Message:
    # Validate thread and authorization
    thread = await get_thread(db, thread_id, sender_id)
    
    message = Message(
        thread_id=thread.id,
        sender_id=sender_id,
        content=message_in.content,
        document_url=message_in.document_url,
        budget=message_in.budget
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)
    
    # Fetch with sender info
    result = await db.execute(select(Message).options(selectinload(Message.sender)).where(Message.id == message.id))
    return result.scalars().first()
