from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import User, Problem
import datetime

router = APIRouter(prefix="/stats", tags=["Stats"])

@router.get("/sidebar")
async def get_sidebar_stats(db: AsyncSession = Depends(get_db)):
    # 1. Total Solvers (total users)
    total_solvers_result = await db.execute(select(func.count(User.id)))
    total_solvers = total_solvers_result.scalar()

    # 2. Total Posts
    total_posts_result = await db.execute(select(func.count(Problem.id)))
    total_posts = total_posts_result.scalar()

    # 3. Trending Categories (Top 6 by problem count)
    trending_cats_result = await db.execute(
        select(func.lower(Problem.category), func.count(Problem.id))
        .group_by(func.lower(Problem.category))
        .order_by(func.count(Problem.id).desc())
        .limit(6)
    )
    trending_categories = [row[0].capitalize() for row in trending_cats_result.all()]

    # 4. Top Contributors (Top 3 users by post count)
    # Using a subquery or join to count problems per user
    top_contributors_result = await db.execute(
        select(User, func.count(Problem.id).label('post_count'))
        .join(Problem, User.id == Problem.user_id)
        .group_by(User.id)
        .order_by(func.count(Problem.id).desc())
        .limit(3)
    )
    
    top_contributors = []
    for row in top_contributors_result.all():
        user = row[0]
        top_contributors.append({
            "id": user.id,
            "name": user.name,
            "role": user.poster_type.capitalize() if user.poster_type else "Member",
            "avatar_url": user.avatar_url
        })

    # Add K suffix for large numbers to simulate the UI
    solvers_str = f"{total_solvers / 1000:.1f}K" if total_solvers >= 1000 else str(total_solvers)

    return {
        "total_solvers": solvers_str,
        "weekly_posts": total_posts,
        "trending_categories": trending_categories,
        "top_contributors": top_contributors
    }
