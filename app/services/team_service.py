from typing import List

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import roles as R
from app.models import Team, TeamMember, User

MAX_TEAM_SIZE = 8


def _team_query():
    return select(Team).options(selectinload(Team.members).selectinload(TeamMember.user))


async def get_team(db: AsyncSession, team_id: int) -> Team:
    team = (await db.execute(_team_query().where(Team.id == team_id).execution_options(populate_existing=True))).scalars().first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def is_member(team: Team, user: User) -> bool:
    return any(m.user_id == user.id for m in team.members)


async def create_team(db: AsyncSession, name: str, leader: User) -> Team:
    if leader.role != R.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can create teams")
    team = Team(name=name.strip(), leader_id=leader.id)
    db.add(team)
    await db.flush()
    db.add(TeamMember(team_id=team.id, user_id=leader.id))
    await db.commit()
    return await get_team(db, team.id)


async def my_teams(db: AsyncSession, user: User) -> List[Team]:
    ids = select(TeamMember.team_id).where(TeamMember.user_id == user.id)
    result = await db.execute(_team_query().where(Team.id.in_(ids)).order_by(Team.id.desc()))
    return list(result.scalars().all())


async def view_team(db: AsyncSession, team_id: int, viewer: User) -> Team:
    team = await get_team(db, team_id)
    if not (is_member(team, viewer) or viewer.role in (R.EXPERT, R.ADMIN)):
        raise HTTPException(status_code=404, detail="Team not found")
    return team


async def add_member(db: AsyncSession, team_id: int, leader: User, user_id: int) -> Team:
    team = await get_team(db, team_id)
    if team.leader_id != leader.id:
        raise HTTPException(status_code=403, detail="Only the team leader can add members")
    target = (await db.execute(select(User).where(User.id == user_id))).scalars().first()
    # same message for "no such user" and "not a student" so the endpoint cannot be used to probe accounts
    if target is None or target.role != R.STUDENT:
        raise HTTPException(status_code=404, detail="No student found with that id")
    if is_member(team, target):
        raise HTTPException(status_code=409, detail="That student is already in the team")
    if len(team.members) >= MAX_TEAM_SIZE:
        raise HTTPException(status_code=409, detail=f"A team can have at most {MAX_TEAM_SIZE} members")
    db.add(TeamMember(team_id=team.id, user_id=target.id))
    await db.commit()
    return await get_team(db, team.id)


async def search_students(db: AsyncSession, q: str, limit: int = 10) -> List[User]:
    like = f"%{q.strip().lower()}%"
    result = await db.execute(
        select(User).where(User.role == R.STUDENT, func.lower(User.name).like(like)).order_by(User.name).limit(limit)
    )
    return list(result.scalars().all())
