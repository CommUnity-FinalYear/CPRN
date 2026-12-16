from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import roles as R
from app.core.rate_limit import rate_limit
from app.database import get_db
from app.dependencies.auth import get_verified_user, require_roles, require_student, require_expert
from app.models import User
from app.schemas.proposal import ProposalCreate, ProposalResponse, ProposalUpdate, ReviewCreate
from app.services import proposal_service

router = APIRouter(prefix="/proposals", tags=["Proposals"])


@router.post(
    "", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("create-proposal", 20, 3600))],
)
async def create_proposal(data: ProposalCreate, user: User = Depends(require_student), db: AsyncSession = Depends(get_db)):
    """A student team submits a structured proposal for a problem (screened by abuse detection)."""
    return await proposal_service.create_proposal(db, data, user)


@router.get("/mine", response_model=List[ProposalResponse])
async def my_proposals(user: User = Depends(require_student), db: AsyncSession = Depends(get_db)):
    return await proposal_service.my_proposals(db, user)


@router.get("/review-queue", response_model=List[ProposalResponse])
async def review_queue(
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
    user: User = Depends(require_expert), db: AsyncSession = Depends(get_db),
):
    """Submitted proposals awaiting an expert decision (only proposals that passed moderation)."""
    return await proposal_service.review_queue(db, skip, limit)


@router.get("", response_model=List[ProposalResponse])
async def list_proposals(
    problem_id: int = Query(...), user: User = Depends(get_verified_user), db: AsyncSession = Depends(get_db)
):
    """Proposals for one problem that the caller is allowed to see (own team, the problem's author, experts, admins)."""
    return await proposal_service.list_for_problem(db, problem_id, user)


@router.get("/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(proposal_id: int, user: User = Depends(get_verified_user), db: AsyncSession = Depends(get_db)):
    return await proposal_service.get_proposal(db, proposal_id, user)


@router.put("/{proposal_id}", response_model=ProposalResponse)
async def update_proposal(
    proposal_id: int, data: ProposalUpdate, user: User = Depends(require_student), db: AsyncSession = Depends(get_db)
):
    """Revise a submitted / change-requested proposal (re-screened, goes back to the review queue)."""
    return await proposal_service.update_proposal(db, proposal_id, data, user)


@router.post("/{proposal_id}/withdraw", response_model=ProposalResponse)
async def withdraw_proposal(proposal_id: int, user: User = Depends(require_student), db: AsyncSession = Depends(get_db)):
    return await proposal_service.withdraw(db, proposal_id, user)


@router.post("/{proposal_id}/reviews", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
async def review_proposal(
    proposal_id: int, data: ReviewCreate, user: User = Depends(require_expert), db: AsyncSession = Depends(get_db)
):
    """Expert decision: approve | reject | request_changes, with 1-5 rubric scores and written feedback.
    Only users with the `expert` role may call this; each review is kept in the proposal's review history."""
    return await proposal_service.review_proposal(db, proposal_id, user, data)
