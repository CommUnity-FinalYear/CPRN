"""Administration commands (the only way to create the first administrator).

    python -m app.cli set-role --email someone@example.org --role admin
    python -m app.cli list-staff

Run inside the API container with:  docker exec <api-container> python -m app.cli set-role ...
"""
import argparse
import asyncio
import sys

from sqlalchemy import select

from app.core.roles import ALL_ROLES
from app.database import AsyncSessionLocal, engine
from app.models import User


async def _set_role(email: str, role: str) -> int:
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email.lower()))).scalars().first()
        if not user:
            print(f"no user with e-mail {email}", file=sys.stderr)
            return 1
        old = user.role
        user.role = role
        await db.commit()
        print(f"user #{user.id}: role {old} -> {role}")
        return 0


async def _list_staff() -> int:
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(User).where(User.role.in_(["expert", "admin"])).order_by(User.role, User.id))).scalars().all()
        for u in rows:
            print(f"#{u.id}\t{u.role}\t{u.email}")
        if not rows:
            print("(no experts or administrators yet)")
        return 0


async def _main(argv) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("set-role", help="set a user's role")
    p.add_argument("--email", required=True)
    p.add_argument("--role", required=True, choices=ALL_ROLES)
    sub.add_parser("list-staff", help="list experts and administrators")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "set-role":
            return await _set_role(args.email, args.role)
        return await _list_staff()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
