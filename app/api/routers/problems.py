from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database import get_db
from app.schemas.problem import ProblemCreate, ProblemUpdate, ProblemResponse
from app.services import problem_service
from app.dependencies.auth import get_current_active_user
from app.models import User

router = APIRouter(prefix="/problems", tags=["Problems"])

@router.get("", response_model=List[ProblemResponse])
async def list_problems(
    category: Optional[str] = Query(None),
    sort: Optional[str] = Query("newest"),
    db: AsyncSession = Depends(get_db)
):
    return await problem_service.get_problems(db, category=category, sort=sort)

@router.get("/{problem_id}", response_model=ProblemResponse)
async def get_problem(problem_id: int, db: AsyncSession = Depends(get_db)):
    return await problem_service.get_problem(db, problem_id)

@router.post("", response_model=ProblemResponse)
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
