from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies.auth import require_admin
from app.models import User
from app.schemas.admin import AdminUserResponse, RoleUpdate
from app.schemas.moderation import ModerationDecision, ModerationRecordDetail, ModerationRecordResponse
from app.services import admin_service, moderation_service

router = APIRouter(prefix="/admin", tags=["Admin"])


# ── users & roles ──
@router.get("/users", response_model=List[AdminUserResponse])
async def list_users(
    role: Optional[Literal["community", "student", "expert", "admin"]] = None,
    q: Optional[str] = Query(None, max_length=100),
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db),
):
    return await admin_service.list_users(db, role=role, q=q, skip=skip, limit=limit)


@router.put("/users/{user_id}/role", response_model=AdminUserResponse)
async def set_user_role(
    user_id: int, data: RoleUpdate, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    """The only way (besides the `python -m app.cli set-role` command) to make someone an expert or administrator."""
    return await admin_service.set_role(db, admin, user_id, data.role)


# ── moderation queue ──
@router.get("/moderation", response_model=List[ModerationRecordResponse])
async def moderation_queue(
    status: Literal["flagged", "approved", "rejected", "changes_requested", "auto_approved", "all"] = "flagged",
    content_type: Optional[Literal["problem", "proposal", "comment"]] = None,
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db),
):
    """Submissions held by automated abuse detection, highest risk first."""
    return await moderation_service.list_queue(db, status_filter=status, content_type=content_type, skip=skip, limit=limit)


@router.get("/moderation/{record_id}", response_model=ModerationRecordDetail)
async def moderation_record(record_id: int, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """One record with the full audit trail of automated and administrator decisions."""
    return await moderation_service.get_record(db, record_id)


@router.post("/moderation/{record_id}/decision", response_model=ModerationRecordDetail)
async def moderation_decision(
    record_id: int, data: ModerationDecision, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    """approve | reject | request_changes. Rejecting or requesting changes requires a note. Always logged."""
    return await moderation_service.decide(db, record_id, admin, data.action, data.note)


# ── analytics & feedback ──
@router.get("/analytics")
async def analytics(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Aggregate pilot metrics (counts only; no personal data)."""
    return await admin_service.analytics(db)


@router.get("/feedback/summary")
async def feedback_summary(
    round: str = Query("pilot-1", max_length=40, pattern=r"^[A-Za-z0-9_.-]+$"),
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db),
):
    return await admin_service.feedback_summary(db, round)
