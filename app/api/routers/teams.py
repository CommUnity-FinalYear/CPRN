from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies.auth import get_verified_user, require_student
from app.models import User
from app.schemas.team import TeamCreate, TeamMemberAdd, TeamResponse
from app.schemas.user import PublicUserResponse
from app.services import team_service

router = APIRouter(prefix="/teams", tags=["Teams"])


@router.post("", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
async def create_team(data: TeamCreate, user: User = Depends(require_student), db: AsyncSession = Depends(get_db)):
    """A student creates a team and becomes its leader."""
    return await team_service.create_team(db, data.name, user)


@router.get("/mine", response_model=List[TeamResponse])
async def my_teams(user: User = Depends(require_student), db: AsyncSession = Depends(get_db)):
    return await team_service.my_teams(db, user)


@router.get("/student-search", response_model=List[PublicUserResponse])
async def search_students(
    q: str = Query(..., min_length=2, max_length=60),
    user: User = Depends(require_student),
    db: AsyncSession = Depends(get_db),
):
    """Find students by name to add to a team (public fields only – never e-mail addresses)."""
    return await team_service.search_students(db, q)


@router.get("/{team_id}", response_model=TeamResponse)
async def get_team(team_id: int, user: User = Depends(get_verified_user), db: AsyncSession = Depends(get_db)):
    return await team_service.view_team(db, team_id, user)


@router.post("/{team_id}/members", response_model=TeamResponse)
async def add_member(
    team_id: int, data: TeamMemberAdd, user: User = Depends(require_student), db: AsyncSession = Depends(get_db)
):
    """Team leader adds another student to the team."""
    return await team_service.add_member(db, team_id, user, data.user_id)
