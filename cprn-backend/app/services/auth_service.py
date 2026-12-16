import hashlib
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import HTTPException, status
from jose import jwt, JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.config import settings
from app.core.oauth import verify_google_token
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models import User
from app.schemas.user import UserCreate

logger = structlog.get_logger()

# Used to make failed logins for unknown e-mails take as long as for known ones (no user enumeration by timing).
_DUMMY_HASH = get_password_hash("dummy-password-for-timing-equalisation")


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email.lower()))
    return result.scalars().first()


# ───────────────────────────── registration & login ─────────────────────────────

async def create_user_direct(db: AsyncSession, user_in: UserCreate) -> User:
    """Create a local account.

    The account starts with `is_email_verified = False`: nobody has proven they own the address yet. A
    verification link is e-mailed by the router. Until verified, the account is just a *claim* on that address –
    see `authenticate_google_user` for why that matters.
    """
    email = user_in.email.lower()
    if await get_user_by_email(db, email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )
    user = User(
        name=user_in.name,
        email=email,
        password_hash=get_password_hash(user_in.password),
        poster_type=user_in.poster_type,
        org_name=user_in.org_name,
        auth_provider="local",
        is_email_verified=False,
        role=user_in.role,   # schema restricts this to community | student
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(db, email)
    if not user or not user.password_hash:
        verify_password(password, _DUMMY_HASH)  # equalise timing
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


async def authenticate_google_user(db: AsyncSession, token: str) -> tuple[User, str]:
    token_info = await verify_google_token(token)
    email = (token_info.get("email") or "").lower()
    if not email:
        raise HTTPException(status_code=400, detail="Google authentication did not provide an email")
    if not token_info.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google account email is not verified")

    name = token_info.get("name") or email.split("@")[0]
    avatar_url = token_info.get("picture")
    google_provider_id = token_info.get("sub")

    user = await get_user_by_email(db, email)

    if user:
        if user.google_provider_id and user.google_provider_id != google_provider_id:
            raise HTTPException(status_code=409, detail="A different Google account is already linked to this email")
        if not user.google_provider_id:
            if user.password_hash and not user.is_email_verified:
                # ACCOUNT PRE-HIJACKING DEFENCE.
                # This local account was created with a password but its e-mail was never verified, so whoever
                # set that password may not own the address. Google has just proven that the person signing in
                # does. Keep the account (and its data) but discard the unproven password so that nobody who
                # pre-registered the address can still log in.
                logger.warning("unverified_local_password_discarded_on_google_link", user_id=user.id)
                user.password_hash = None
            user.google_provider_id = google_provider_id
            user.auth_provider = "local_and_google" if user.password_hash else "google"
        user.is_email_verified = True   # Google verified this address
        await db.commit()
        await db.refresh(user)
    else:
        user = User(
            name=name,
            email=email,
            password_hash=None,
            poster_type="individual",
            avatar_url=avatar_url,
            auth_provider="google",
            google_provider_id=google_provider_id,
            is_email_verified=True,
            role="community",
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    return user, create_access_token(subject=str(user.id))


# ───────────────────────────── e-mail verification ─────────────────────────────

def generate_email_verification_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode = {"exp": expire, "sub": email.lower(), "type": "email_verification"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


async def verify_email(db: AsyncSession, token: str) -> User | None:
    """Mark the address as verified. Only `email_verification` tokens are accepted."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
    if payload.get("type") != "email_verification" or not payload.get("sub"):
        return None
    user = await get_user_by_email(db, payload["sub"])
    if not user:
        return None
    if not user.is_email_verified:
        user.is_email_verified = True
        await db.commit()
        await db.refresh(user)
    return user


# ───────────────────────────── password reset ─────────────────────────────

def _pw_fingerprint(user: User) -> str:
    """Short fingerprint of the current password hash. Embedded in reset tokens so a token stops working as soon
    as the password changes (i.e. reset links are single-use)."""
    return hashlib.sha256((user.password_hash or "").encode()).hexdigest()[:16]


def generate_password_reset_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=1)
    to_encode = {"exp": expire, "sub": user.email, "type": "password_reset", "ph": _pw_fingerprint(user)}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


async def reset_password(db: AsyncSession, token: str, new_password: str) -> bool:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return False
    if payload.get("type") != "password_reset" or not payload.get("sub"):
        return False

    user = await get_user_by_email(db, payload["sub"])
    if not user or payload.get("ph") != _pw_fingerprint(user):
        return False   # unknown user, or the token was already used / password changed since it was issued

    if user.google_provider_id and not user.password_hash:
        user.auth_provider = "local_and_google"
    user.password_hash = get_password_hash(new_password)
    user.is_email_verified = True    # the reset link was delivered to the mailbox, so ownership is proven
    await db.commit()
    return True
