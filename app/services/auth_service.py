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

async def register_user(db: AsyncSession, user_in: UserCreate) -> User:
    email = user_in.email.lower()
    existing_user = await get_user_by_email(db, email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The user with this email already exists in the system.",
        )
    
    hashed_password = get_password_hash(user_in.password)
    user = User(
        name=user_in.name,
        email=email,
        password_hash=hashed_password,
        poster_type=user_in.poster_type,
        org_name=user_in.org_name,
        avatar_url=user_in.avatar_url,
        auth_provider="local"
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
