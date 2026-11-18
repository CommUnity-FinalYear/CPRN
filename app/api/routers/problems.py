from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Literal
from app.database import get_db
from app.core import roles as R
from app.core.rate_limit import rate_limit
from app.schemas.problem import ProblemCreate, ProblemUpdate, ProblemResponse
from app.schemas.comment import CommentResponse, CommentCreate
from app.services import problem_service
from app.dependencies.auth import get_optional_user, get_verified_user, require_roles
from app.models import User

router = APIRouter(prefix="/problems", tags=["Problems"])


@router.get("/category-counts", response_model=Dict[str, int])
async def get_category_counts(db: AsyncSession = Depends(get_db)):
    """Return post count per category (approved posts only) — used by the sidebar."""
    return await problem_service.get_category_counts(db)


@router.get("", response_model=List[ProblemResponse])
async def list_problems(
    q: Optional[str] = Query(None, max_length=200, description="Search text (title, category, description, details)"),
    category: Optional[str] = Query(None),
    author_id: Optional[int] = Query(None),
    sort: Optional[str] = Query(None, description="relevance (default when q is given) | newest | popular | likes | comments"),
    mode: Literal["ranked", "keyword", "category"] = Query(
        "ranked", description="Retrieval method used with q: ranked (full-text relevance), keyword or category baselines"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    viewer: Optional[User] = Depends(get_optional_user),
):
    return await problem_service.get_problems(
        db, viewer=viewer, q=q, category=category, author_id=author_id, sort=sort, mode=mode, skip=skip, limit=limit
    )


@router.get("/{problem_id}", response_model=ProblemResponse)
async def get_problem(
    problem_id: int, db: AsyncSession = Depends(get_db), viewer: Optional[User] = Depends(get_optional_user)
):
    return await problem_service.get_problem(db, problem_id, viewer)


@router.post(
    "", response_model=ProblemResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("create-problem", 20, 3600))],
)
async def create_problem(
    problem_in: ProblemCreate,
    current_user: User = Depends(require_roles(R.COMMUNITY, R.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Post a problem. Content is screened by automated abuse detection; suspicious posts are held for review
    (`moderation_status` = pending) and are not publicly visible until an administrator approves them."""
    return await problem_service.create_problem(db, problem_in, current_user)


@router.put("/{problem_id}", response_model=ProblemResponse)
async def update_problem(
    problem_id: int,
    problem_in: ProblemUpdate,
    current_user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
):
    return await problem_service.update_problem(db, problem_id, problem_in, current_user)


@router.delete("/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_problem(
    problem_id: int,
    current_user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
):
    await problem_service.delete_problem(db, problem_id, current_user)


@router.post("/{problem_id}/like", status_code=status.HTTP_200_OK, dependencies=[Depends(rate_limit("like", 120, 3600))])
async def toggle_like(
    problem_id: int,
    current_user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle your like on a problem (one like per user). Returns {"likes": n, "liked": bool}."""
    return await problem_service.toggle_like(db, problem_id, current_user)


@router.get("/{problem_id}/comments", response_model=List[CommentResponse])
async def get_comments(
    problem_id: int, db: AsyncSession = Depends(get_db), viewer: Optional[User] = Depends(get_optional_user)
):
    return await problem_service.get_comments(db, problem_id, viewer)


@router.post(
    "/{problem_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("comment", 60, 3600))],
)
async def create_comment(
    problem_id: int,
    comment_in: CommentCreate,
    current_user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
):
    return await problem_service.create_comment(db, problem_id, current_user, comment_in)
