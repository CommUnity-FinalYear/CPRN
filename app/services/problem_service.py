from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status
from app.models import Problem, ProblemStats
from app.schemas.problem import ProblemCreate, ProblemUpdate
from typing import List

async def get_problems(db: AsyncSession, category: str = None, sort: str = None) -> List[Problem]:
    query = select(Problem).options(selectinload(Problem.author), selectinload(Problem.stats))
    
    if category:
        query = query.where(Problem.category == category)
        
    # Simplified sorting for MVP
    if sort == "newest":
        query = query.order_by(Problem.created_at.desc())
    # Note: Sorting by likes/comments would require a join with ProblemStats
        
    result = await db.execute(query)
    return result.scalars().all()

async def get_problem(db: AsyncSession, problem_id: int) -> Problem:
    query = select(Problem).options(
        selectinload(Problem.author), 
        selectinload(Problem.stats)
    ).where(Problem.id == problem_id).execution_options(populate_existing=True)
    
    result = await db.execute(query)
    problem = result.scalars().first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    
    # Increment views
    if problem.stats:
        problem.stats.views += 1
        await db.commit()
        
    return problem

async def create_problem(db: AsyncSession, problem_in: ProblemCreate, user_id: int) -> Problem:
    problem = Problem(
        **problem_in.model_dump(),
        user_id=user_id
    )
    db.add(problem)
    await db.commit()
    await db.refresh(problem)
    
    # Initialize stats
    stats = ProblemStats(problem_id=problem.id)
    db.add(stats)
    await db.commit()
    
    # Fetch with relationships
    return await get_problem(db, problem.id)

async def update_problem(db: AsyncSession, problem_id: int, problem_in: ProblemUpdate, user_id: int) -> Problem:
    problem = await get_problem(db, problem_id)
    if problem.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to update this problem")
        
    update_data = problem_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(problem, field, value)
        
    await db.commit()
    await db.refresh(problem)
    return await get_problem(db, problem.id)

async def delete_problem(db: AsyncSession, problem_id: int, user_id: int):
    problem = await get_problem(db, problem_id)
    if problem.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this problem")
        
    await db.delete(problem)
    await db.commit()
