"""Administrator functions: user/role management and privacy-preserving pilot analytics + feedback."""
import statistics
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import roles as R
from app.models import (
    Comment, Feedback, ModerationRecord, PostLike, Problem, Proposal, ProposalReview, Team, User,
)
from app.schemas.admin import FeedbackCreate


# ───────────────────────────── users / roles ─────────────────────────────

async def list_users(db: AsyncSession, *, role: Optional[str], q: Optional[str], skip: int, limit: int) -> List[User]:
    query = select(User)
    if role:
        query = query.where(User.role == role)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        query = query.where(func.lower(User.name).like(like) | func.lower(User.email).like(like))
    return list((await db.execute(query.order_by(User.id).offset(skip).limit(limit))).scalars().all())


async def set_role(db: AsyncSession, admin: User, user_id: int, role: str) -> User:
    if role not in R.ALL_ROLES:
        raise HTTPException(status_code=422, detail="Unknown role")
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Administrators cannot change their own role")
    user = (await db.execute(select(User).where(User.id == user_id))).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.role = role
    await db.commit()
    await db.refresh(user)
    return user


# ───────────────────────────── feedback (SUS) ─────────────────────────────

def sus_score(answers: List[int]) -> float:
    """Standard System Usability Scale scoring (Brooke, 1996): odd items contribute (x-1), even items (5-x);
    the sum is multiplied by 2.5 -> 0..100."""
    if len(answers) != 10 or any(a < 1 or a > 5 for a in answers):
        raise ValueError("SUS needs ten answers between 1 and 5")
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


async def submit_feedback(db: AsyncSession, user: User, data: FeedbackCreate) -> Feedback:
    if any(a < 1 or a > 5 for a in data.sus_answers):
        raise HTTPException(status_code=422, detail="Each SUS answer must be between 1 and 5")
    existing = (
        await db.execute(select(Feedback.id).where(Feedback.user_id == user.id, Feedback.round == data.round))
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="You have already submitted feedback for this round")
    fb = Feedback(
        user_id=user.id, round=data.round, role=user.role, sus_answers=list(data.sus_answers),
        sus_score=sus_score(data.sus_answers), would_use_again=data.would_use_again,
        comment=(data.comment or "").strip() or None,
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)
    return fb


async def feedback_summary(db: AsyncSession, round_: str) -> dict:
    rows = (await db.execute(select(Feedback).where(Feedback.round == round_))).scalars().all()
    scores = [r.sus_score for r in rows]
    by_role: dict = {}
    for r in rows:
        by_role.setdefault(r.role, []).append(r.sus_score)
    return {
        "round": round_,
        "responses": len(rows),
        "sus_mean": round(statistics.fmean(scores), 2) if scores else None,
        "sus_sd": round(statistics.stdev(scores), 2) if len(scores) > 1 else None,
        "would_use_again_mean": round(statistics.fmean([r.would_use_again for r in rows]), 2) if rows else None,
        "by_role": {k: {"n": len(v), "sus_mean": round(statistics.fmean(v), 2)} for k, v in by_role.items()},
        # free-text comments are returned WITHOUT any user identifier
        "comments": [r.comment for r in rows if r.comment],
        "note": "Real participant data only; empty until real users submit the questionnaire.",
    }


# ───────────────────────────── aggregate analytics ─────────────────────────────

async def _count_by(db: AsyncSession, column, *where) -> dict:
    q = select(column, func.count()).group_by(column)
    for w in where:
        q = q.where(w)
    return {k: v for k, v in (await db.execute(q)).all()}


async def analytics(db: AsyncSession) -> dict:
    """Aggregate counts only – no names, e-mail addresses or per-user rows are ever returned."""
    now = datetime.now(timezone.utc)

    async def scalar(q):
        return (await db.execute(q)).scalar_one()

    users_by_role = await _count_by(db, User.role)
    avg_review = await scalar(select(func.avg(ProposalReview.overall_score)))
    return {
        "generated_at": now.isoformat(),
        "users": {
            "registered_total": sum(users_by_role.values()),
            "by_role": users_by_role,
            "email_verified": await scalar(select(func.count(User.id)).where(User.is_email_verified.is_(True))),
            "active_last_7_days": await scalar(select(func.count(User.id)).where(User.last_active_at >= now - timedelta(days=7))),
            "active_last_30_days": await scalar(select(func.count(User.id)).where(User.last_active_at >= now - timedelta(days=30))),
        },
        "problems": {
            "submitted_total": await scalar(select(func.count(Problem.id))),
            "by_moderation_status": await _count_by(db, Problem.moderation_status),
            "by_category": await _count_by(db, Problem.category, Problem.moderation_status == "approved"),
        },
        "teams": {"total": await scalar(select(func.count(Team.id)))},
        "proposals": {
            "submitted_total": await scalar(select(func.count(Proposal.id))),
            "by_status": await _count_by(db, Proposal.status),
            "approved": await scalar(select(func.count(Proposal.id)).where(Proposal.status == "approved")),
            "by_moderation_status": await _count_by(db, Proposal.moderation_status),
        },
        "reviews": {
            "total": await scalar(select(func.count(ProposalReview.id))),
            "by_decision": await _count_by(db, ProposalReview.decision),
            "mean_weighted_score": round(float(avg_review), 3) if avg_review is not None else None,
        },
        "moderation": {
            "records_by_status": await _count_by(db, ModerationRecord.status),
            "by_content_type": await _count_by(db, ModerationRecord.content_type),
        },
        "engagement": {
            "comments_total": await scalar(select(func.count(Comment.id))),
            "likes_total": await scalar(select(func.count()).select_from(PostLike)),
        },
        "feedback": {"responses_total": await scalar(select(func.count(Feedback.id)))},
        "not_measured": {
            "completed_projects": "Milestone/completion tracking is not implemented, so this cannot be reported.",
            "note": "These are system counts from this database. Whether they describe a real pilot depends on who used it.",
        },
    }
