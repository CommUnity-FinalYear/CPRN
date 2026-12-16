"""Demo data for LOCAL DEVELOPMENT ONLY.

    SEED_DEMO_PASSWORD='choose-a-password' python seed.py

Safety (the previous version ran `TRUNCATE problems CASCADE` and used a fixed password):
  * never deletes or truncates anything – it only INSERTS rows that do not exist yet (safe to re-run);
  * refuses to run when ENVIRONMENT=production;
  * needs SEED_DEMO_PASSWORD to be set explicitly (no built-in password);
  * demo users are e-mail-verified, because there is no mailbox behind the example.com addresses.
"""
import asyncio
import os
import sys

from sqlalchemy.future import select

from app.core.config import settings
from app.core.security import get_password_hash
from app.database import AsyncSessionLocal, engine
from app.models import Problem, ProblemStats, User

CATEGORIES = [
    "healthcare", "education", "fintech", "b2b services", "technology", "design", "science", "marketing", "lifestyle",
]

USERS_DATA = [
    {"name": "Alice Wonderland", "email": "alice@example.com", "role": "community", "poster_type": "individual"},
    {"name": "Bob Builder", "email": "bob@example.com", "role": "student", "poster_type": "individual"},
    {"name": "Charlie Chaplin", "email": "charlie@example.com", "role": "student", "poster_type": "individual"},
    {"name": "Dana Expert", "email": "dana.expert@example.com", "role": "expert", "poster_type": "individual"},
    {"name": "Admin Demo", "email": "admin.demo@example.com", "role": "admin", "poster_type": "individual"},
]


async def seed() -> None:
    if settings.ENVIRONMENT == "production":
        sys.exit("refusing to seed demo data when ENVIRONMENT=production")
    password = os.environ.get("SEED_DEMO_PASSWORD", "")
    if len(password) < 8:
        sys.exit("set SEED_DEMO_PASSWORD (at least 8 characters) to seed demo accounts")

    async with AsyncSessionLocal() as db:
        users = {}
        added_users = 0
        for u in USERS_DATA:
            user = (await db.execute(select(User).where(User.email == u["email"]))).scalars().first()
            if not user:
                user = User(
                    name=u["name"], email=u["email"], password_hash=get_password_hash(password),
                    poster_type=u["poster_type"], auth_provider="local", is_email_verified=True, role=u["role"],
                )
                db.add(user)
                await db.flush()
                added_users += 1
            users[u["email"]] = user

        owner = users["alice@example.com"]
        added_problems = 0
        for category in CATEGORIES:
            for i in range(2):
                title = f"Demo: {category.capitalize()} problem {i + 1}"
                exists = (await db.execute(select(Problem.id).where(Problem.title == title, Problem.user_id == owner.id))).first()
                if exists:
                    continue
                problem = Problem(
                    title=title,
                    description=f"A demonstration problem in the {category} space, used to try out the feed and proposals.",
                    details=f"Detailed text for {title}. Local development seed data - not real content.",
                    category=category,
                    project_type="paid" if i % 2 == 0 else "open_source",
                    timeline="3-months",
                    user_id=owner.id,
                    moderation_status="approved",
                )
                db.add(problem)
                await db.flush()
                db.add(ProblemStats(problem_id=problem.id, likes=0, comments=0, views=0))
                added_problems += 1

        await db.commit()
        print(f"Seed complete (nothing deleted). Added {added_users} users and {added_problems} problems.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
