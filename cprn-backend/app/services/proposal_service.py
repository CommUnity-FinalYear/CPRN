"""Structured proposals and the expert review workflow.

State machine (Proposal.status):
    submitted ──review: approve──────────▶ approved            (terminal; at most one approved per problem)
    submitted ──review: reject───────────▶ rejected            (terminal)
    submitted ──review: request_changes──▶ changes_requested ──team revises──▶ submitted (revision + 1)
    submitted | changes_requested ──team withdraws──▶ withdrawn
Every review is appended to ProposalReview and never edited (review history).
Proposals are also passed through abuse detection (moderation_status); held proposals are invisible to experts
and to the problem author until an administrator releases them.
"""
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import roles as R
from app.core.config import settings
from app.models import Problem, Proposal, ProposalReview, Team, TeamMember, User
from app.schemas.proposal import ProposalCreate, ProposalUpdate, ReviewCreate
from app.services import moderation_service

EDITABLE_STATUSES = ("submitted", "changes_requested")
APPROVAL_MIN_SCORE = 3.0   # an expert cannot approve a proposal whose weighted score is below 3 / 5


def _opts():
    return (
        selectinload(Proposal.submitter),
        selectinload(Proposal.team),
        selectinload(Proposal.problem),
        selectinload(Proposal.reviews).selectinload(ProposalReview.reviewer),
    )


async def _load(db: AsyncSession, proposal_id: int, *, lock: bool = False) -> Proposal:
    q = select(Proposal).options(*_opts()).where(Proposal.id == proposal_id).execution_options(populate_existing=True)
    if lock:
        q = q.with_for_update(of=Proposal)
    proposal = (await db.execute(q)).scalars().first()
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return proposal


async def _team_member_ids(db: AsyncSession, team_id: int) -> set:
    rows = await db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team_id))
    return {r[0] for r in rows.all()}


async def _is_team_member(db: AsyncSession, proposal: Proposal, user: User) -> bool:
    return user.id in await _team_member_ids(db, proposal.team_id)


async def _can_view(db: AsyncSession, proposal: Proposal, user: User) -> bool:
    if user.role == R.ADMIN:
        return True
    if await _is_team_member(db, proposal, user):
        return True
    if proposal.moderation_status != "approved":
        return False          # held by abuse detection: only the team and administrators can see it
    if user.role == R.EXPERT:
        return True
    return user.role == R.COMMUNITY and proposal.problem.user_id == user.id   # the problem's own author


async def get_proposal(db: AsyncSession, proposal_id: int, user: User) -> Proposal:
    proposal = await _load(db, proposal_id)
    if not await _can_view(db, proposal, user):
        raise HTTPException(status_code=404, detail="Proposal not found")
    return proposal


async def create_proposal(db: AsyncSession, data: ProposalCreate, user: User) -> Proposal:
    if user.role != R.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can submit proposals")
    problem = (await db.execute(select(Problem).where(Problem.id == data.problem_id))).scalars().first()
    if not problem or problem.moderation_status != "approved":
        raise HTTPException(status_code=404, detail="Problem not found")
    if problem.user_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot submit a proposal to your own problem")
    if user.id not in await _team_member_ids(db, data.team_id):
        raise HTTPException(status_code=403, detail="You are not a member of that team")
    dup = (
        await db.execute(select(Proposal.id).where(Proposal.problem_id == data.problem_id, Proposal.team_id == data.team_id))
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="This team has already submitted a proposal for this problem")

    proposal = Proposal(
        problem_id=data.problem_id, team_id=data.team_id, submitted_by=user.id,
        title=data.title.strip(), summary=data.summary.strip(), approach=data.approach.strip(),
        timeline=data.timeline, budget=data.budget, document_url=data.document_url,
        status="submitted", moderation_status="pending", revision=1,
    )
    db.add(proposal)
    await db.flush()
    await moderation_service.screen(
        db, content_type="proposal", content=proposal, author_id=user.id,
        title=proposal.title, body=f"{proposal.summary}\n{proposal.approach}", problem_id=proposal.problem_id,
    )
    await db.commit()
    return await _load(db, proposal.id)


async def update_proposal(db: AsyncSession, proposal_id: int, data: ProposalUpdate, user: User) -> Proposal:
    proposal = await _load(db, proposal_id, lock=True)
    if not await _is_team_member(db, proposal, user):
        raise HTTPException(status_code=404, detail="Proposal not found")
    if proposal.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail=f"A proposal that is '{proposal.status}' can no longer be edited")
    if proposal.moderation_status == "rejected":
        raise HTTPException(status_code=403, detail="This proposal was rejected by a moderator and can no longer be edited")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No changes supplied")
    for k, v in changes.items():
        setattr(proposal, k, v.strip() if isinstance(v, str) else v)
    proposal.revision += 1
    proposal.status = "submitted"        # a revised proposal goes back to the expert queue

    was_changes_requested = proposal.moderation_status == "changes_requested"
    await moderation_service.screen(
        db, content_type="proposal", content=proposal, author_id=user.id,
        title=proposal.title, body=f"{proposal.summary}\n{proposal.approach}", problem_id=proposal.problem_id,
        is_edit=True, force_review=was_changes_requested,
    )
    await db.commit()
    return await _load(db, proposal_id)


async def withdraw(db: AsyncSession, proposal_id: int, user: User) -> Proposal:
    proposal = await _load(db, proposal_id, lock=True)
    if not await _is_team_member(db, proposal, user):
        raise HTTPException(status_code=404, detail="Proposal not found")
    if proposal.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail=f"A proposal that is '{proposal.status}' cannot be withdrawn")
    proposal.status = "withdrawn"
    await db.commit()
    return await _load(db, proposal_id)


def weighted_score(r: ReviewCreate) -> float:
    """Eq. (4) of the paper: E = sum(q_i * w_i) with normalised weights, on the 1-5 rubric scale."""
    w = [
        settings.REVIEW_WEIGHT_FEASIBILITY, settings.REVIEW_WEIGHT_TECHNICAL,
        settings.REVIEW_WEIGHT_IMPACT, settings.REVIEW_WEIGHT_IMPLEMENTATION,
    ]
    q = [r.feasibility, r.technical_quality, r.impact, r.implementation]
    total = sum(w) or 1.0
    return round(sum(qi * wi for qi, wi in zip(q, w)) / total, 3)


_DECISION_TO_STATUS = {"approve": "approved", "reject": "rejected", "request_changes": "changes_requested"}


async def review_proposal(db: AsyncSession, proposal_id: int, expert: User, data: ReviewCreate) -> Proposal:
    if expert.role != R.EXPERT:
        raise HTTPException(status_code=403, detail="Only experts can review proposals")
    proposal = await _load(db, proposal_id, lock=True)
    if proposal.moderation_status != "approved":
        raise HTTPException(status_code=409, detail="This proposal is held for moderation and cannot be reviewed yet")
    if proposal.status != "submitted":
        raise HTTPException(status_code=409, detail=f"A proposal that is '{proposal.status}' is not awaiting review")

    score = weighted_score(data)
    if data.decision == "approve":
        if score < APPROVAL_MIN_SCORE:
            raise HTTPException(
                status_code=422,
                detail=f"A proposal with a weighted score below {APPROVAL_MIN_SCORE:.1f}/5 cannot be approved (score {score:.2f})",
            )
        already = (
            await db.execute(
                select(Proposal.id).where(
                    Proposal.problem_id == proposal.problem_id, Proposal.status == "approved", Proposal.id != proposal.id
                )
            )
        ).first()
        if already:
            raise HTTPException(status_code=409, detail="Another proposal has already been approved for this problem")

    db.add(ProposalReview(
        proposal_id=proposal.id, reviewer_id=expert.id, proposal_revision=proposal.revision, decision=data.decision,
        feasibility=data.feasibility, technical_quality=data.technical_quality, impact=data.impact,
        implementation=data.implementation, overall_score=score, feedback=data.feedback.strip(),
    ))
    proposal.status = _DECISION_TO_STATUS[data.decision]
    await db.commit()
    return await _load(db, proposal_id)


async def list_for_problem(db: AsyncSession, problem_id: int, user: User) -> List[Proposal]:
    q = select(Proposal).options(*_opts()).where(Proposal.problem_id == problem_id)
    if user.role != R.ADMIN:
        member_of = select(TeamMember.team_id).where(TeamMember.user_id == user.id)
        visible = [Proposal.team_id.in_(member_of)]                       # my own team's proposals, always
        if user.role == R.EXPERT:
            visible.append(Proposal.moderation_status == "approved")
        if user.role == R.COMMUNITY:
            owns = select(Problem.id).where(Problem.id == problem_id, Problem.user_id == user.id)
            visible.append((Proposal.moderation_status == "approved") & Proposal.problem_id.in_(owns))
        q = q.where(or_(*visible))
    return list((await db.execute(q.order_by(Proposal.id.desc()))).scalars().all())


async def my_proposals(db: AsyncSession, user: User) -> List[Proposal]:
    member_of = select(TeamMember.team_id).where(TeamMember.user_id == user.id)
    q = select(Proposal).options(*_opts()).where(Proposal.team_id.in_(member_of)).order_by(Proposal.updated_at.desc())
    return list((await db.execute(q)).scalars().all())


async def review_queue(db: AsyncSession, skip: int = 0, limit: int = 50) -> List[Proposal]:
    q = (
        select(Proposal).options(*_opts())
        .where(Proposal.status == "submitted", Proposal.moderation_status == "approved")
        .order_by(Proposal.updated_at.asc()).offset(skip).limit(limit)
    )
    return list((await db.execute(q)).scalars().all())
