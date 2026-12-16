from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.core.config import settings
from app.core import roles as R
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer()

_ACTIVITY_GRANULARITY = timedelta(minutes=10)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _user_from_token(token: str, db: AsyncSession) -> User | None:
    """Return the user for a valid *access* token, else None. Reset/verification tokens are never accepted here."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
    if payload.get("type") != "access":
        return None
    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        return None
    return (await db.execute(select(User).where(User.id == user_id))).scalars().first()


async def _touch(user: User, db: AsyncSession) -> None:
    """Record coarse activity (at most every 10 minutes) – used only for aggregate pilot analytics."""
    now = datetime.now(timezone.utc)
    if user.last_active_at is None or now - user.last_active_at > _ACTIVITY_GRANULARITY:
        # Core UPDATE that leaves `updated_at` untouched (activity is not a profile change), then re-read the row so
        # no server-generated attribute is left expired (lazy IO during response serialisation would fail).
        await db.execute(update(User).where(User.id == user.id).values(last_active_at=now, updated_at=User.updated_at))
        await db.commit()
        await db.refresh(user)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme), db: AsyncSession = Depends(get_db)
):
    user = await _user_from_token(credentials.credentials, db)
    if user is None:
        raise _unauthorized()
    await _touch(user, db)
    return user


async def get_current_active_user(current_user: User = Depends(get_current_user)):
    return current_user


async def get_optional_user(
    db: AsyncSession = Depends(get_db),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
) -> User | None:
    """Returns the current user if a valid token is provided, else None."""
    if not credentials:
        return None
    return await _user_from_token(credentials.credentials, db)


async def get_verified_user(current_user: User = Depends(get_current_active_user)) -> User:
    """Authenticated user whose e-mail is verified (enforced only when REQUIRE_EMAIL_VERIFICATION is on)."""
    if settings.REQUIRE_EMAIL_VERIFICATION and not current_user.is_email_verified:
        raise HTTPException(status_code=403, detail="Please verify your e-mail address before doing this.")
    return current_user


def require_roles(*allowed: str):
    """Dependency factory: only users whose role is in `allowed` may call the endpoint (checked against the DB
    on every request, so a role change by an administrator takes effect immediately)."""
    assert all(r in R.ALL_ROLES for r in allowed), "unknown role"

    async def _dep(current_user: User = Depends(get_verified_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action requires one of the following roles: {', '.join(allowed)}",
            )
        return current_user

    return _dep


require_student = require_roles(R.STUDENT)
require_expert = require_roles(R.EXPERT)
require_admin = require_roles(R.ADMIN)
