from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status
from app.models import User, follows_table
from app.schemas.user import UserUpdate
from app.core.security import verify_password, get_password_hash
import structlog

logger = structlog.get_logger()


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalars().first()


async def update_user(db: AsyncSession, user: User, user_in: UserUpdate) -> User:
    # UserUpdate only declares name / org_name / avatar_url / poster_type, so a client can never change its own
    # role, e-mail, verification flag or auth provider through this path.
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


async def toggle_follow(db: AsyncSession, follower_id: int, followed_id: int) -> dict:
    """Follow / unfollow. Works directly on the association table: exactly one row per (follower, followed)."""
    if follower_id == followed_id:
        raise HTTPException(status_code=400, detail="Cannot follow yourself")
    if not await get_user_by_id(db, followed_id):
        raise HTTPException(status_code=404, detail="User not found")

    cond = (follows_table.c.follower_id == follower_id) & (follows_table.c.followed_id == followed_id)
    existing = (await db.execute(select(follows_table.c.follower_id).where(cond))).first()
    if existing:
        await db.execute(delete(follows_table).where(cond))
        result = "unfollowed"
    else:
        await db.execute(insert(follows_table).values(follower_id=follower_id, followed_id=followed_id))
        result = "followed"
    await db.commit()
    count = (
        await db.execute(select(func.count()).select_from(follows_table).where(follows_table.c.followed_id == followed_id))
    ).scalar_one()
    return {"status": result, "followers_count": count}
