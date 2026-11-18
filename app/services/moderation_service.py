"""Backend-enforced content moderation shared by problems, proposals and comments.

Flow (called from the *service layer*, so there is no API path that skips it):
  1. the content row is created with moderation_status = "pending" and flushed (so it has an id);
  2. `screen()` runs the abuse detector, upserts the ModerationRecord, writes an audit event and sets the final
     moderation_status of the content: "approved" (risk < threshold) or "pending" (held for an administrator);
  3. administrators decide through `decide()`: approve | reject | request_changes – each decision is logged.

Moderation statuses on content:  approved · pending · rejected · changes_requested
Record statuses:                 auto_approved · flagged · approved · rejected · changes_requested
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

import structlog
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models import Comment, ModerationEvent, ModerationRecord, Problem, Proposal, User
from app.services import abuse_detector
from app.services.abuse_detector import Reference

logger = structlog.get_logger()

CONTENT_MODELS = {"problem": Problem, "proposal": Proposal, "comment": Comment}
REFERENCE_LIMIT = 300

_DECISION_TO_STATUS = {"approve": "approved", "reject": "rejected", "request_changes": "changes_requested"}
_RECORD_TO_CONTENT = {
    "auto_approved": "approved",
    "approved": "approved",
    "flagged": "pending",
    "rejected": "rejected",
    "changes_requested": "changes_requested",
}


async def _problem_references(db: AsyncSession, author_id: int, exclude_id: Optional[int]) -> List[Reference]:
    q = select(Problem.id, Problem.user_id, Problem.title, Problem.description, Problem.details).where(
        Problem.moderation_status != "rejected"
    )
    if exclude_id is not None:
        q = q.where(Problem.id != exclude_id)
    rows = (await db.execute(q.order_by(Problem.id.desc()).limit(REFERENCE_LIMIT))).all()
    return [
        Reference(text=f"{r.title}\n{r.description}\n{r.details or ''}", same_author=(r.user_id == author_id), ref_id=r.id)
        for r in rows
    ]


async def _proposal_references(db: AsyncSession, author_id: int, problem_id: int, exclude_id: Optional[int]) -> List[Reference]:
    q = select(Proposal.id, Proposal.submitted_by, Proposal.title, Proposal.summary, Proposal.approach).where(
        or_(Proposal.problem_id == problem_id, Proposal.submitted_by == author_id)
    )
    if exclude_id is not None:
        q = q.where(Proposal.id != exclude_id)
    rows = (await db.execute(q.order_by(Proposal.id.desc()).limit(REFERENCE_LIMIT))).all()
    return [
        Reference(text=f"{r.title}\n{r.summary}\n{r.approach}", same_author=(r.submitted_by == author_id), ref_id=r.id)
        for r in rows
    ]


async def _comment_references(db: AsyncSession, author_id: int, problem_id: int, exclude_id: Optional[int]) -> List[Reference]:
    q = select(Comment.id, Comment.author_id, Comment.content).where(
        or_(Comment.problem_id == problem_id, Comment.author_id == author_id)
    )
    if exclude_id is not None:
        q = q.where(Comment.id != exclude_id)
    rows = (await db.execute(q.order_by(Comment.id.desc()).limit(REFERENCE_LIMIT))).all()
    return [Reference(text=r.content, same_author=(r.author_id == author_id), ref_id=r.id) for r in rows]


async def screen(
    db: AsyncSession,
    *,
    content_type: str,
    content,                      # Problem | Proposal | Comment instance, already flushed (has .id)
    author_id: int,
    title: str,
    body: str,
    problem_id: Optional[int] = None,   # needed for proposal/comment duplicate lookups
    is_edit: bool = False,
    force_review: bool = False,         # e.g. an author re-submits after an administrator requested changes
) -> ModerationRecord:
    """Run automated abuse detection on `content`, persist the outcome and set content.moderation_status."""
    if content_type not in CONTENT_MODELS:
        raise ValueError(f"unknown content type {content_type}")

    if settings.MODERATION_ENABLED:
        if content_type == "problem":
            refs = await _problem_references(db, author_id, content.id)
        elif content_type == "proposal":
            refs = await _proposal_references(db, author_id, problem_id, content.id)
        else:
            refs = await _comment_references(db, author_id, problem_id, content.id)
        result = abuse_detector.analyze(title=title, body=body, references=refs)
    else:
        result = abuse_detector.RiskResult(risk_score=0.0, signals=[])

    auto_flagged = settings.MODERATION_ENABLED and result.flagged(settings.MODERATION_FLAG_THRESHOLD)
    # content an administrator sent back for changes always returns to the queue so a human confirms the fix
    flagged = auto_flagged or force_review
    new_status = "flagged" if flagged else "auto_approved"

    rec = (
        await db.execute(
            select(ModerationRecord).where(
                ModerationRecord.content_type == content_type, ModerationRecord.content_id == content.id
            )
        )
    ).scalars().first()
    snapshot = f"{title}\n{body}"[:2000]
    prev_status = rec.status if rec else None

    if rec is None:
        rec = ModerationRecord(
            content_type=content_type, content_id=content.id, author_id=author_id,
            status=new_status, risk_score=result.risk_score, reasons=result.reasons(), content_snapshot=snapshot,
        )
        db.add(rec)
        await db.flush()
    else:
        rec.status = new_status
        rec.risk_score = result.risk_score
        rec.reasons = result.reasons()
        rec.content_snapshot = snapshot
        rec.reviewed_by = None
        rec.reviewed_at = None
        rec.admin_note = None

    db.add(ModerationEvent(
        record_id=rec.id, actor_id=None,
        action="resubmitted" if is_edit else "auto_check",
        from_status=prev_status, to_status=new_status, risk_score=result.risk_score,
        note=(
            ("re-submitted after changes were requested; " if force_review and not auto_flagged else "")
            + "held for administrator review: " + "; ".join(f"{s.rule} ({s.weight:.2f})" for s in result.signals)
        ) if flagged else None,
    ))
    content.moderation_status = _RECORD_TO_CONTENT[new_status]
    await db.flush()
    if flagged:
        logger.info("content_flagged", content_type=content_type, content_id=content.id, risk=round(result.risk_score, 3),
                    rules=[s.rule for s in result.signals])
    return rec


async def list_queue(
    db: AsyncSession, *, status_filter: str = "flagged", content_type: Optional[str] = None, skip: int = 0, limit: int = 50
) -> List[ModerationRecord]:
    q = select(ModerationRecord).options(selectinload(ModerationRecord.author))
    if status_filter != "all":
        q = q.where(ModerationRecord.status == status_filter)
    if content_type:
        q = q.where(ModerationRecord.content_type == content_type)
    q = q.order_by(ModerationRecord.risk_score.desc(), ModerationRecord.id.asc()).offset(skip).limit(limit)
    return list((await db.execute(q)).scalars().all())


async def get_record(db: AsyncSession, record_id: int) -> ModerationRecord:
    rec = (
        await db.execute(
            select(ModerationRecord)
            .options(selectinload(ModerationRecord.author), selectinload(ModerationRecord.events))
            .where(ModerationRecord.id == record_id)
            # re-read from the database even if the object is already in the session: after a decision the audit
            # trail must include the event that was just written
            .execution_options(populate_existing=True)
        )
    ).scalars().first()
    if not rec:
        raise HTTPException(status_code=404, detail="Moderation record not found")
    return rec


async def decide(db: AsyncSession, record_id: int, admin: User, action: str, note: Optional[str]) -> ModerationRecord:
    """Administrator decision. Always logged. `reject` and `request_changes` require an explanatory note."""
    if action not in _DECISION_TO_STATUS:
        raise HTTPException(status_code=422, detail="Invalid action")
    if action != "approve" and not (note and note.strip()):
        raise HTTPException(status_code=422, detail="A note is required when rejecting or requesting changes")
    rec = await get_record(db, record_id)
    new_status = _DECISION_TO_STATUS[action]
    if rec.status == new_status:
        raise HTTPException(status_code=409, detail=f"Record is already '{new_status}'")

    model = CONTENT_MODELS[rec.content_type]
    content = (await db.execute(select(model).where(model.id == rec.content_id))).scalars().first()

    db.add(ModerationEvent(
        record_id=rec.id, actor_id=admin.id, action=action, from_status=rec.status, to_status=new_status,
        risk_score=rec.risk_score, note=note,
    ))
    rec.status = new_status
    rec.reviewed_by = admin.id
    rec.reviewed_at = datetime.now(timezone.utc)
    rec.admin_note = note
    if content is not None:
        content.moderation_status = _RECORD_TO_CONTENT[new_status]
        if rec.content_type == "comment":
            from app.services import problem_service   # local import: avoids a circular import
            await db.flush()
            await problem_service.recount_comments(db, content.problem_id)
    await db.commit()
    return await get_record(db, record_id)


async def my_statuses(db: AsyncSession, user_id: int) -> List[ModerationRecord]:
    """Non-approved moderation outcomes of a user's own content (what the author may see)."""
    q = (
        select(ModerationRecord)
        .where(ModerationRecord.author_id == user_id, ModerationRecord.status.in_(["flagged", "rejected", "changes_requested"]))
        .order_by(ModerationRecord.updated_at.desc())
    )
    return list((await db.execute(q)).scalars().all())


async def status_for(db: AsyncSession, content_type: str, content_ids: List[int]) -> Dict[int, ModerationRecord]:
    if not content_ids:
        return {}
    rows = (
        await db.execute(
            select(ModerationRecord).where(
                ModerationRecord.content_type == content_type, ModerationRecord.content_id.in_(content_ids)
            )
        )
    ).scalars().all()
    return {r.content_id: r for r in rows}
