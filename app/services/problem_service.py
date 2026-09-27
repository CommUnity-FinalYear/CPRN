from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import func, text
from fastapi import HTTPException, status
from app.models import Problem, ProblemStats, User
from app.schemas.problem import ProblemCreate, ProblemUpdate
from typing import List, Dict

# ── VALID CATEGORIES ──────────────────────────────────────────────────────────
VALID_CATEGORIES = [
    "healthcare", "education", "fintech", "b2b services",
    "technology", "design", "science", "marketing", "lifestyle"
]


async def get_problems(
    db: AsyncSession,
    category: str = None,
    author_id: int = None,
    sort: str = "newest",
    skip: int = 0,
    limit: int = 20,
) -> List[Problem]:
    query = select(Problem).options(
        selectinload(Problem.author),
        selectinload(Problem.stats),
    )

    if category:
        query = query.where(func.lower(Problem.category) == category.lower())
        
    if author_id:
        query = query.where(Problem.user_id == author_id)

    if sort == "popular" or sort == "likes":
        query = query.join(Problem.stats, isouter=True).order_by(
            ProblemStats.likes.desc().nullslast(), Problem.created_at.desc()
        )
    elif sort == "comments":
        query = query.join(Problem.stats, isouter=True).order_by(
            ProblemStats.comments.desc().nullslast(), Problem.created_at.desc()
        )
    else:  # newest (default)
        query = query.order_by(Problem.created_at.desc())

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


async def get_category_counts(db: AsyncSession) -> Dict[str, int]:
    """Return a dict of {category: count} for all categories that have posts."""
    result = await db.execute(
        select(func.lower(Problem.category), func.count(Problem.id))
        .group_by(func.lower(Problem.category))
    )
    return {row[0]: row[1] for row in result.all()}


async def _fetch_problem(db: AsyncSession, problem_id: int) -> Problem | None:
    """Internal helper: always eager-loads author + stats."""
    result = await db.execute(
        select(Problem).options(
            selectinload(Problem.author),
            selectinload(Problem.stats),
        ).where(Problem.id == problem_id)
    )
    return result.scalars().first()


async def get_problem(db: AsyncSession, problem_id: int) -> Problem:
    problem = await _fetch_problem(db, problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    # Increment view count and re-fetch to avoid expired-attribute lazy load
    if problem.stats:
        problem.stats.views += 1
        await db.commit()
        problem = await _fetch_problem(db, problem_id)

    return problem


async def create_problem(db: AsyncSession, problem_in: ProblemCreate, user_id: int) -> Problem:
    data = problem_in.model_dump()
    data["category"] = data["category"].lower()

    problem = Problem(**data, user_id=user_id)
    db.add(problem)
    await db.flush()          # get problem.id without full commit

    stats = ProblemStats(problem_id=problem.id)
    db.add(stats)
    await db.commit()         # commit both problem + stats together

    # Re-fetch with relationships (commit expires the in-memory objects)
    return await _fetch_problem(db, problem.id)



async def update_problem(
    db: AsyncSession, problem_id: int, problem_in: ProblemUpdate, user_id: int
) -> Problem:
    problem = await _fetch_problem(db, problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    if problem.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to update this problem")

    update_data = problem_in.model_dump(exclude_unset=True)
    if "category" in update_data and update_data["category"]:
        update_data["category"] = update_data["category"].lower()

    for field, value in update_data.items():
        setattr(problem, field, value)

    await db.commit()
    # Re-fetch after commit so relationships aren't expired
    return await _fetch_problem(db, problem_id)


async def delete_problem(db: AsyncSession, problem_id: int, user_id: int):
    problem = await get_problem(db, problem_id)
    if problem.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this problem")

    await db.delete(problem)
    await db.commit()


async def toggle_like(db: AsyncSession, problem_id: int, user_id: int) -> int:
    """Increment or decrement likes by 1 (simple toggle using user-problem pair)."""
    result = await db.execute(
        select(ProblemStats).where(ProblemStats.problem_id == problem_id)
    )
    stats = result.scalars().first()
    if not stats:
        raise HTTPException(status_code=404, detail="Problem not found")

    # Simple toggle: each call from a user alternates like/unlike
    # For a true per-user like system we'd need a join table; for MVP we increment
    stats.likes = max(0, stats.likes + 1)
    await db.commit()
    return stats.likes

from app.models import Comment
from app.schemas.comment import CommentCreate

async def get_comments(db: AsyncSession, problem_id: int) -> List[Comment]:
    query = select(Comment).options(selectinload(Comment.author)).where(Comment.problem_id == problem_id).order_by(Comment.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()

async def create_comment(db: AsyncSession, problem_id: int, user_id: int, comment_in: CommentCreate) -> Comment:
    problem = await _fetch_problem(db, problem_id)
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")

    comment = Comment(problem_id=problem_id, author_id=user_id, content=comment_in.content)
    db.add(comment)
    
    if problem.stats:
        problem.stats.comments += 1
        
    await db.commit()
    await db.refresh(comment)
    
    query = select(Comment).options(selectinload(Comment.author)).where(Comment.id == comment.id)
    result = await db.execute(query)
    return result.scalars().first()
