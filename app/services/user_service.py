from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import HTTPException, status
from app.models import User
from app.schemas.user import UserUpdate, ChangePasswordRequest
from app.core.security import verify_password, get_password_hash
import structlog

logger = structlog.get_logger()


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalars().first()


async def update_user(db: AsyncSession, user: User, user_in: UserUpdate) -> User:
    update_data = user_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return user


async def change_password(
    db: AsyncSession,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    # OAuth-only users have no password hash — they must set one via reset
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account uses social login. Please use 'Forgot Password' to set a password.",
        )
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    user.password_hash = get_password_hash(new_password)
    await db.commit()

from sqlalchemy.orm import selectinload

async def get_user_with_follows(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(
        select(User)
        .options(selectinload(User.followers), selectinload(User.following))
        .where(User.id == user_id)
    )
    return result.scalars().first()

async def toggle_follow(db: AsyncSession, follower_id: int, followed_id: int) -> dict:
    if follower_id == followed_id:
        raise HTTPException(status_code=400, detail="Cannot follow yourself")
    
    follower = await get_user_with_follows(db, follower_id)
    followed = await get_user_with_follows(db, followed_id)
    
    if not follower or not followed:
        raise HTTPException(status_code=404, detail="User not found")
        
    is_following = any(u.id == followed_id for u in follower.following)
    
    if is_following:
        follower.following = [u for u in follower.following if u.id != followed_id]
        followed.followers = [u for u in followed.followers if u.id != follower_id]
        status = "unfollowed"
    else:
        follower.following.append(followed)
        followed.followers.append(follower)
        status = "followed"
        
    await db.commit()
    return {"status": status, "followers_count": len(followed.followers)}
