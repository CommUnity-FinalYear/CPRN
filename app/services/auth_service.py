from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import HTTPException, status
from app.models import User
from app.schemas.user import UserCreate
from app.core.security import get_password_hash, verify_password, create_access_token
from app.core.oauth import verify_google_token
import structlog

logger = structlog.get_logger()

async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalars().first()

def generate_pending_registration_token(name: str, email: str, password: str, poster_type: str, org_name: str = None) -> str:
    """Encode registration data in a JWT. No DB write happens yet."""
    hashed_password = get_password_hash(password)
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode = {
        "exp": expire,
        "sub": email,
        "type": "pending_registration",
        "name": name,
        "password_hash": hashed_password,
        "poster_type": poster_type,
        "org_name": org_name,
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def register_user(db: AsyncSession, user_in: UserCreate) -> str:
    """Validate email is not taken, then return a signed pending-registration token."""
    email = user_in.email.lower()
    existing_user = await get_user_by_email(db, email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The user with this email already exists in the system.",
        )
    return generate_pending_registration_token(
        name=user_in.name,
        email=email,
        password=user_in.password,
        poster_type=user_in.poster_type,
        org_name=user_in.org_name,
    )

async def create_user_direct(db: AsyncSession, user_in: UserCreate) -> User:
    """Create user immediately in DB without email verification flow."""
    email = user_in.email.lower()
    existing_user = await get_user_by_email(db, email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )
    hashed_password = get_password_hash(user_in.password)
    user = User(
        name=user_in.name,
        email=email,
        password_hash=hashed_password,
        poster_type=user_in.poster_type,
        org_name=user_in.org_name,
        auth_provider="local",
        is_email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(db, email.lower())
    if not user:
        return None
    if user.auth_provider != "local" and not user.password_hash:
        # User created via OAuth, cannot login via password unless they set one
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user

async def authenticate_google_user(db: AsyncSession, token: str) -> tuple[User, str]:
    token_info = await verify_google_token(token)
    email = token_info.get("email").lower()
    name = token_info.get("name")
    
    if not name and email:
        name = email.split('@')[0]
        
    avatar_url = token_info.get("picture")
    google_provider_id = token_info.get("sub")
    
    if not email:
        raise HTTPException(status_code=400, detail="Google authentication did not provide an email")
        
    if not token_info.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google account email is not verified")
        
    user = await get_user_by_email(db, email)
    
    if user:
        # Link account if not already linked
        if not user.google_provider_id:
            user.google_provider_id = google_provider_id
            if user.auth_provider == "local":
                user.auth_provider = "local_and_google"
            await db.commit()
            await db.refresh(user)
    else:
        # Create new user based on Google info
        user = User(
            name=name,
            email=email,
            password_hash=None, # No password for Google users by default
            poster_type="individual", # Default, can be changed by user later
            avatar_url=avatar_url,
            auth_provider="google",
            google_provider_id=google_provider_id
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        
    access_token = create_access_token(subject=str(user.id))
    return user, access_token


from jose import jwt, JWTError
from datetime import datetime, timedelta, timezone
from app.core.config import settings

def generate_email_verification_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode = {"exp": expire, "sub": email, "type": "email_verification"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def verify_email(db: AsyncSession, token: str) -> User | None:
    """Handle two cases:
    1. pending_registration token → create the user, mark verified, return user.
    2. email_verification token (legacy re-send) → find existing user, mark verified.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        token_type = payload.get("type")
        email: str = payload.get("sub")
        if not email:
            return None
    except JWTError:
        return None

    if token_type == "pending_registration":
        # Check if user was already created (double-click guard)
        existing = await get_user_by_email(db, email)
        if existing:
            if not existing.is_email_verified:
                existing.is_email_verified = True
                await db.commit()
                await db.refresh(existing)
            return existing

        # Create user now — only on verified click
        user = User(
            name=payload.get("name"),
            email=email,
            password_hash=payload.get("password_hash"),
            poster_type=payload.get("poster_type", "individual"),
            org_name=payload.get("org_name"),
            auth_provider="local",
            is_email_verified=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    elif token_type == "email_verification":
        user = await get_user_by_email(db, email)
        if not user:
            return None
        user.is_email_verified = True
        await db.commit()
        return user

    return None

def generate_password_reset_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=1)
    to_encode = {"exp": expire, "sub": email, "type": "password_reset"}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def reset_password(db: AsyncSession, token: str, new_password: str) -> bool:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "password_reset":
            return False
        email: str = payload.get("sub")
        if email is None:
            return False
    except JWTError:
        return False
        
    user = await get_user_by_email(db, email)
    if not user:
        return False
        
    # Check if they logged in with Google/OAuth and do not have a password
    if user.auth_provider != "local" and not user.password_hash:
        user.auth_provider = f"local_and_{user.auth_provider}"
        
    user.password_hash = get_password_hash(new_password)
    await db.commit()
    return True
