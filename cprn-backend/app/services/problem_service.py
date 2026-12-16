import re
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import roles as R
from app.models import Comment, PostLike, Problem, ProblemStats, User
from app.schemas.comment import CommentCreate
from app.schemas.problem import ProblemCreate, ProblemUpdate
from app.services import moderation_service

# ── VALID CATEGORIES ──────────────────────────────────────────────────────────
VALID_CATEGORIES = [
    "healthcare", "education", "fintech", "b2b services",
    "technology", "design", "science", "marketing", "lifestyle"
]

SEARCH_MODES = ("ranked", "keyword", "category")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MAX_QUERY_TOKENS = 12


def query_tokens(q: Optional[str]) -> List[str]:
    """Lower-cased alphanumeric tokens of a search string (de-duplicated, order kept). Only [a-z0-9] survives, so
    the tokens can be passed to PostgreSQL's tsquery / ILIKE safely."""
    seen: List[str] = []
    for t in _TOKEN_RE.findall((q or "").lower()):
        if len(t) >= 2 and t not in seen:
            seen.append(t)
    return seen[:_MAX_QUERY_TOKENS]


def _is_admin(viewer: Optional[User]) -> bool:
    return viewer is not None and viewer.role == R.ADMIN


def _visibility(viewer: Optional[User]):
    """Public content is moderation_status == 'approved'. Authors additionally see their own held content and
    administrators see everything."""
    if _is_admin(viewer):
        return None
    if viewer is None:
        return Problem.moderation_status == "approved"
    return or_(Problem.moderation_status == "approved", Problem.user_id == viewer.id)


# ───────────────────────────── listing / search ─────────────────────────────

async def get_problems(
    db: AsyncSession,
    *,
    viewer: Optional[User] = None,
    q: Optional[str] = None,
    category: Optional[str] = None,
    author_id: Optional[int] = None,
    sort: Optional[str] = None,
    mode: str = "ranked",
    skip: int = 0,
    limit: int = 20,
) -> List[Problem]:
    """List / search problems.

    `mode` selects the retrieval method when `q` is given (the same endpoint is used by the evaluation):
      ranked   – PostgreSQL full-text search over a weighted vector (title A > category B > description C >
                 details D), English stemming, OR-of-terms query, ordered by ts_rank_cd (relevance)   [proposed]
      keyword  – baseline: a problem matches if ANY query term occurs (case-insensitive substring) in title,
                 description or details; no ranking, newest first
      category – baseline: ignores the text and returns the selected category, newest first
    """
    if mode not in SEARCH_MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {', '.join(SEARCH_MODES)}")

    query = select(Problem).options(selectinload(Problem.author), selectinload(Problem.stats))
    vis = _visibility(viewer)
    if vis is not None:
        query = query.where(vis)
    if category:
        query = query.where(func.lower(Problem.category) == category.lower())
    if author_id:
        query = query.where(Problem.user_id == author_id)

    tokens = query_tokens(q)
    relevance_order = None
    if mode == "category":
        tokens = []          # baseline: query text is ignored by design
    elif tokens and mode == "ranked":
        tsq = func.to_tsquery("english", " | ".join(tokens))
        query = query.where(Problem.search_vector.op("@@")(tsq))
        relevance_order = func.ts_rank_cd(Problem.search_vector, tsq, 1)
    elif tokens and mode == "keyword":
        conds = []
        for t in tokens:
            like = f"%{t}%"
            conds.append(or_(Problem.title.ilike(like), Problem.description.ilike(like), Problem.details.ilike(like)))
        query = query.where(or_(*conds))
    elif q and not tokens and mode in ("ranked", "keyword"):
        return []            # the text had no searchable terms

    if relevance_order is not None and sort in (None, "relevance"):
        query = query.order_by(relevance_order.desc(), Problem.created_at.desc(), Problem.id.desc())
    elif sort in ("popular", "likes"):
        query = query.join(Problem.stats, isouter=True).order_by(
            ProblemStats.likes.desc().nullslast(), Problem.created_at.desc(), Problem.id.desc()
        )
    elif sort == "comments":
        query = query.join(Problem.stats, isouter=True).order_by(
            ProblemStats.comments.desc().nullslast(), Problem.created_at.desc(), Problem.id.desc()
        )
    else:  # newest (default)
        query = query.order_by(Problem.created_at.desc(), Problem.id.desc())

    query = query.offset(skip).limit(limit)
    problems = list((await db.execute(query)).scalars().all())
    await _mark_liked(db, problems, viewer)
    return problems


async def _mark_liked(db: AsyncSession, problems: List[Problem], viewer: Optional[User]) -> None:
    liked: set = set()
    if viewer is not None and problems:
        rows = await db.execute(
            select(PostLike.problem_id).where(
                PostLike.user_id == viewer.id, PostLike.problem_id.in_([p.id for p in problems])
            )
        )
        liked = {r[0] for r in rows.all()}
    for p in problems:
        p.liked_by_me = p.id in liked   # transient attribute read by ProblemResponse


async def get_category_counts(db: AsyncSession) -> Dict[str, int]:
    """Return a dict of {category: count} for approved problems only."""
    result = await db.execute(
        select(func.lower(Problem.category), func.count(Problem.id))
        .where(Problem.moderation_status == "approved")
        .group_by(func.lower(Problem.category))
    )
    return {row[0]: row[1] for row in result.all()}


# ───────────────────────────── single problem ─────────────────────────────

async def _fetch_problem(db: AsyncSession, problem_id: int) -> Problem | None:
    """Internal helper: always eager-loads author + stats. Does NOT apply visibility rules."""
    result = await db.execute(
        select(Problem).options(
            selectinload(Problem.author),
            selectinload(Problem.stats),
        ).where(Problem.id == problem_id).execution_options(populate_existing=True)
    )
    return result.scalars().first()


def _can_see(problem: Problem, viewer: Optional[User]) -> bool:
    return (
        problem.moderation_status == "approved"
        or _is_admin(viewer)
        or (viewer is not None and problem.user_id == viewer.id)
    )


async def get_visible_problem(db: AsyncSession, problem_id: int, viewer: Optional[User]) -> Problem:
    problem = await _fetch_problem(db, problem_id)
    if not problem or not _can_see(problem, viewer):
        raise HTTPException(status_code=404, detail="Problem not found")   # held content is indistinguishable from absent
    return problem


async def get_problem(db: AsyncSession, problem_id: int, viewer: Optional[User] = None) -> Problem:
    problem = await get_visible_problem(db, problem_id, viewer)
    if problem.moderation_status == "approved":
        # atomic increment (no lost updates under concurrent views)
        await db.execute(update(ProblemStats).where(ProblemStats.problem_id == problem_id).values(views=ProblemStats.views + 1))
        await db.commit()
        problem = await _fetch_problem(db, problem_id)
    await _mark_liked(db, [problem], viewer)
    return problem


# ───────────────────────────── create / update / delete ─────────────────────────────

def _body_of(description: str, details: Optional[str]) -> str:
    if details and details.strip() and details.strip() != description.strip():
        return f"{description}\n{details}"
    return description


async def create_problem(db: AsyncSession, problem_in: ProblemCreate, user: User) -> Problem:
    data = problem_in.model_dump()
    data["category"] = data["category"].lower()

    # created as "pending" and only becomes visible if the moderation service lets it through
    problem = Problem(**data, user_id=user.id, moderation_status="pending")
    db.add(problem)
    await db.flush()
    db.add(ProblemStats(problem_id=problem.id, likes=0, comments=0, views=0))
    await moderation_service.screen(
        db, content_type="problem", content=problem, author_id=user.id,
        title=problem.title, body=_body_of(problem.description, problem.details),
    )
    await db.commit()
    created = await _fetch_problem(db, problem.id)
    await _mark_liked(db, [created], user)
    return created


async def update_problem(db: AsyncSession, problem_id: int, problem_in: ProblemUpdate, user: User) -> Problem:
    problem = await _fetch_problem(db, problem_id)
    if not problem or not _can_see(problem, user):
        raise HTTPException(status_code=404, detail="Problem not found")
    if problem.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to update this problem")
    if problem.moderation_status == "rejected":
        raise HTTPException(status_code=403, detail="This problem was rejected by a moderator and can no longer be edited")

    update_data = problem_in.model_dump(exclude_unset=True)
    if "category" in update_data and update_data["category"]:
        update_data["category"] = update_data["category"].lower()
    for field, value in update_data.items():
        setattr(problem, field, value)

    # Every edit is screened again, otherwise approved content could be swapped for abusive text afterwards.
    was_changes_requested = problem.moderation_status == "changes_requested"
    await moderation_service.screen(
        db, content_type="problem", content=problem, author_id=user.id,
        title=problem.title, body=_body_of(problem.description, problem.details),
        is_edit=True, force_review=was_changes_requested,
    )
    await db.commit()
    updated = await _fetch_problem(db, problem_id)
    await _mark_liked(db, [updated], user)
    return updated


async def delete_problem(db: AsyncSession, problem_id: int, user: User):
    problem = await _fetch_problem(db, problem_id)
    if not problem or not _can_see(problem, user):
        raise HTTPException(status_code=404, detail="Problem not found")
    if problem.user_id != user.id and not _is_admin(user):
        raise HTTPException(status_code=403, detail="Not authorized to delete this problem")
    await db.delete(problem)
    await db.commit()


# ───────────────────────────── likes ─────────────────────────────

async def toggle_like(db: AsyncSession, problem_id: int, user: User) -> dict:
    """Like if not yet liked, otherwise remove the like. One like per user per problem, safe under concurrency."""
    problem = await _fetch_problem(db, problem_id)
    if not problem or problem.moderation_status != "approved":
        raise HTTPException(status_code=404, detail="Problem not found")
    stats_exists = (await db.execute(select(ProblemStats.problem_id).where(ProblemStats.problem_id == problem_id))).first()
    if not stats_exists:
        db.add(ProblemStats(problem_id=problem_id, likes=0, comments=0, views=0))
        await db.flush()

    inserted = (
        await db.execute(
            pg_insert(PostLike).values(user_id=user.id, problem_id=problem_id)
            .on_conflict_do_nothing().returning(PostLike.user_id)
        )
    ).first()
    if inserted:
        await db.execute(update(ProblemStats).where(ProblemStats.problem_id == problem_id).values(likes=ProblemStats.likes + 1))
        liked = True
    else:
        removed = (
            await db.execute(
                delete(PostLike).where(PostLike.user_id == user.id, PostLike.problem_id == problem_id).returning(PostLike.user_id)
            )
        ).first()
        if removed:
            await db.execute(
                update(ProblemStats).where(ProblemStats.problem_id == problem_id)
                .values(likes=func.greatest(ProblemStats.likes - 1, 0))
            )
        liked = False
    likes = (await db.execute(select(ProblemStats.likes).where(ProblemStats.problem_id == problem_id))).scalar_one()
    await db.commit()
    return {"likes": likes, "liked": liked}


# ───────────────────────────── comments ─────────────────────────────

async def recount_comments(db: AsyncSession, problem_id: int) -> None:
    """stats.comments counts APPROVED comments only; recomputed whenever a comment's visibility changes."""
    n = (
        await db.execute(
            select(func.count(Comment.id)).where(Comment.problem_id == problem_id, Comment.moderation_status == "approved")
        )
    ).scalar_one()
    await db.execute(update(ProblemStats).where(ProblemStats.problem_id == problem_id).values(comments=n))


async def get_comments(db: AsyncSession, problem_id: int, viewer: Optional[User] = None) -> List[Comment]:
    await get_visible_problem(db, problem_id, viewer)
    cond = Comment.moderation_status == "approved"
    if _is_admin(viewer):
        cond = None
    elif viewer is not None:
        cond = or_(cond, Comment.author_id == viewer.id)
    query = select(Comment).options(selectinload(Comment.author)).where(Comment.problem_id == problem_id)
    if cond is not None:
        query = query.where(cond)
    result = await db.execute(query.order_by(Comment.created_at.desc(), Comment.id.desc()))
    return list(result.scalars().all())


async def create_comment(db: AsyncSession, problem_id: int, user: User, comment_in: CommentCreate) -> Comment:
    problem = await _fetch_problem(db, problem_id)
    if not problem or problem.moderation_status != "approved":
        raise HTTPException(status_code=404, detail="Problem not found")

    comment = Comment(problem_id=problem_id, author_id=user.id, content=comment_in.content.strip(), moderation_status="pending")
    db.add(comment)
    await db.flush()
    await moderation_service.screen(
        db, content_type="comment", content=comment, author_id=user.id,
        title="", body=comment.content, problem_id=problem_id,
    )
    await recount_comments(db, problem_id)
    await db.commit()

    result = await db.execute(select(Comment).options(selectinload(Comment.author)).where(Comment.id == comment.id))
    return result.scalars().first()
