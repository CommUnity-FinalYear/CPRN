from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from app.database import get_db
from app.models import User, Problem

router = APIRouter(prefix="/stats", tags=["Stats"])


@router.get("/sidebar")
async def get_sidebar_stats(db: AsyncSession = Depends(get_db)):
    approved = Problem.moderation_status == "approved"

    # 1. Total Solvers (registered users)
    total_solvers = (await db.execute(select(func.count(User.id)))).scalar()

    # 2. Total (approved) posts
    total_posts = (await db.execute(select(func.count(Problem.id)).where(approved))).scalar()

    # 3. Trending Categories (Top 6 by approved problem count)
    trending_cats_result = await db.execute(
        select(func.lower(Problem.category), func.count(Problem.id))
        .where(approved)
        .group_by(func.lower(Problem.category))
        .order_by(func.count(Problem.id).desc())
        .limit(6)
    )
    trending_categories = [row[0].capitalize() for row in trending_cats_result.all()]

    # 4. Top Contributors (Top 3 users by approved post count) – public fields only
    top_contributors_result = await db.execute(
        select(User, func.count(Problem.id).label('post_count'))
        .join(Problem, User.id == Problem.user_id)
        .where(approved)
        .group_by(User.id)
        .order_by(func.count(Problem.id).desc())
        .limit(3)
    )
    top_contributors = [
        {
            "id": row[0].id,
            "name": row[0].name,
            "role": row[0].poster_type.capitalize() if row[0].poster_type else "Member",
            "avatar_url": row[0].avatar_url,
        }
        for row in top_contributors_result.all()
    ]

    solvers_str = f"{total_solvers / 1000:.1f}K" if total_solvers >= 1000 else str(total_solvers)

    return {
        "total_solvers": solvers_str,
        "weekly_posts": total_posts,   # NOTE: all-time approved posts (key name kept for frontend compatibility)
        "trending_categories": trending_categories,
        "top_contributors": top_contributors,
    }
