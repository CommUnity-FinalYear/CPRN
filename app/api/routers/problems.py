from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict
from app.database import get_db
from app.schemas.problem import ProblemCreate, ProblemUpdate, ProblemResponse
from app.services import problem_service
from app.dependencies.auth import get_current_active_user, get_optional_user
from app.models import User

router = APIRouter(prefix="/problems", tags=["Problems"])


@router.get("/category-counts", response_model=Dict[str, int])
async def get_category_counts(db: AsyncSession = Depends(get_db)):
    """Return post count per category — used by the sidebar."""
    return await problem_service.get_category_counts(db)


@router.get("", response_model=List[ProblemResponse])
async def list_problems(
    category: Optional[str] = Query(None),
    author_id: Optional[int] = Query(None),
    sort: Optional[str] = Query("newest"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.get_problems(db, category=category, author_id=author_id, sort=sort, skip=skip, limit=limit)


@router.get("/{problem_id}", response_model=ProblemResponse)
async def get_problem(problem_id: int, db: AsyncSession = Depends(get_db)):
    return await problem_service.get_problem(db, problem_id)


@router.post("", response_model=ProblemResponse, status_code=status.HTTP_201_CREATED)
async def create_problem(
    problem_in: ProblemCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.create_problem(db, problem_in, current_user.id)


@router.put("/{problem_id}", response_model=ProblemResponse)
async def update_problem(
    problem_id: int,
    problem_in: ProblemUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.update_problem(db, problem_id, problem_in, current_user.id)


@router.delete("/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_problem(
    problem_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    await problem_service.delete_problem(db, problem_id, current_user.id)


@router.post("/{problem_id}/like", status_code=status.HTTP_200_OK)
async def toggle_like(
    problem_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """Toggle like on a problem. Returns updated like count."""
    likes = await problem_service.toggle_like(db, problem_id, current_user.id)
    return {"likes": likes}


from app.schemas.comment import CommentResponse, CommentCreate

@router.get("/{problem_id}/comments", response_model=List[CommentResponse])
async def get_comments(
    problem_id: int,
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.get_comments(db, problem_id)

@router.post("/{problem_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    problem_id: int,
    comment_in: CommentCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.create_comment(db, problem_id, current_user.id, comment_in)

