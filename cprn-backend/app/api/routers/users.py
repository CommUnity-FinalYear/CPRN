from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.schemas.user import UserResponse, PublicUserResponse, UserUpdate, ChangePasswordRequest
from app.services import user_service
from app.dependencies.auth import get_current_active_user, get_verified_user
from app.models import User
import structlog

logger = structlog.get_logger()

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_my_profile(current_user: User = Depends(get_current_active_user)):
    """Return the currently authenticated user's own account (includes e-mail)."""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_my_profile(
    user_in: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Update name, org_name, avatar_url or poster_type. Role, e-mail and verification cannot be changed here."""
    return await user_service.update_user(db, current_user, user_in)


@router.post("/me/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Change password for a logged-in user. Requires current password."""
    await user_service.change_password(db, current_user, data.current_password, data.new_password)
    return {"message": "Password changed successfully"}


@router.get("/{user_id}", response_model=PublicUserResponse)
async def get_user_profile(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Public profile by ID. Never includes the e-mail address."""
    user = await user_service.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/{user_id}/follow", status_code=status.HTTP_200_OK)
async def toggle_follow_user(
    user_id: int,
    current_user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle follow/unfollow a user."""
    return await user_service.toggle_follow(db, current_user.id, user_id)
