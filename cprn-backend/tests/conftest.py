"""Test harness.

Tests run against a REAL PostgreSQL (the SQL uses Postgres full-text search, ON CONFLICT, row locks) – the isolated
`community_test` Docker stack, NOT SQLite and never a development/production database:

    python scripts/make_test_env.py                 # once: creates .env.community_test with random credentials
    bash scripts/ct-docker.sh up -d db              # start the isolated Postgres (127.0.0.1:15444)
    bash scripts/ct-docker.sh exec -T db psql -U ct_user -d community_test -c "CREATE DATABASE community_pytest;"
    .venv/Scripts/python -m pytest                  # (TEST_DATABASE_URL is read from .env.community_test)

Safety guards: the target database name must end with "_pytest" or "_test" and the host must be local, otherwise the
run aborts before touching anything. Every test starts from empty tables; the schema is created by
`alembic upgrade head`, so the migrations are exercised on every run.
"""
import os
import pathlib
import subprocess
import sys
from urllib.parse import urlparse

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_env_file(path: pathlib.Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


_file_env = _load_env_file(ROOT / ".env.community_test")
_base_url = os.environ.get("TEST_DATABASE_URL") or _file_env.get("TEST_DATABASE_URL")
if not _base_url:
    pytest.exit("TEST_DATABASE_URL is not set – see the instructions at the top of tests/conftest.py", returncode=2)

# the dedicated database used for pytest (separate from any other database in the same server)
_parsed = urlparse(_base_url)
TEST_DB_NAME = os.environ.get("PYTEST_DB_NAME", "community_pytest")
TEST_DATABASE_URL = _base_url.rsplit("/", 1)[0] + "/" + TEST_DB_NAME
if _parsed.hostname not in ("127.0.0.1", "localhost") or not (TEST_DB_NAME.endswith("_pytest") or TEST_DB_NAME.endswith("_test")):
    pytest.exit(f"refusing to run tests against {_parsed.hostname}/{TEST_DB_NAME}", returncode=2)

# Settings must be in place BEFORE the app is imported. Environment variables override the backend's real .env,
# so no live e-mail / Google credentials can be used by tests.
os.environ.update(
    DATABASE_URL=TEST_DATABASE_URL,
    SECRET_KEY="pytest-secret-key-not-used-anywhere-else-0123456789",
    ENVIRONMENT="test",
    RESEND_API_KEY="",
    GOOGLE_CLIENT_ID="",
    GOOGLE_CLIENT_SECRET="",
    GOOGLE_REDIRECT_URI="",
    FRONTEND_URL="http://localhost:3000",
    RATE_LIMIT_ENABLED="false",
    REQUIRE_EMAIL_VERIFICATION="false",
    MODERATION_ENABLED="true",
    UPLOAD_DIR=str(ROOT / ".pytest_uploads"),
    ENABLE_TEST_LOGIN_PAGE="false",
)
sys.path.insert(0, str(ROOT))

import psycopg2  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402


def _sync_dsn() -> str:
    p = urlparse(TEST_DATABASE_URL.replace("+asyncpg", ""))
    return f"host={p.hostname} port={p.port} user={p.username} password={p.password} dbname={p.path.lstrip('/')}"


@pytest.fixture(scope="session", autouse=True)
def _database_schema():
    """Fresh schema built by the real Alembic migrations (fails loudly if they are broken)."""
    conn = psycopg2.connect(_sync_dsn())
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    conn.close()
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, capture_output=True, text=True, env=os.environ.copy()
    )
    if proc.returncode != 0:
        pytest.exit("alembic upgrade head failed:\n" + proc.stdout[-2000:] + proc.stderr[-2000:], returncode=2)
    yield


@pytest.fixture
def engine():
    # NullPool: each test (own event loop) opens fresh connections – asyncpg connections cannot cross loops
    return create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)


@pytest.fixture
def SessionLocal(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
async def _clean_tables(engine):
    async with engine.begin() as conn:
        tables = (
            await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'"))
        ).scalars().all()
        await conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
    from app.core import rate_limit
    rate_limit.reset()
    yield


@pytest.fixture
async def client(SessionLocal):
    from app.main import app
    from app.database import get_db

    async def override_get_db():
        async with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def make_user(SessionLocal):
    """Create a user directly in the database (any role, verified) and return ids + auth headers."""
    counter = {"n": 0}

    async def _make(role="community", *, email=None, name=None, verified=True, poster_type="individual", password=None):
        from app.core.security import create_access_token, get_password_hash
        from app.models import User

        counter["n"] += 1
        n = counter["n"]
        async with SessionLocal() as s:
            u = User(
                name=name or f"{role.title()} {n}",
                email=email or f"{role}{n}@example.com",
                password_hash=get_password_hash(password) if password else None,
                poster_type=poster_type, auth_provider="local", is_email_verified=verified, role=role,
            )
            s.add(u)
            await s.commit()
            await s.refresh(u)
        token = create_access_token(subject=str(u.id))
        return {"id": u.id, "email": u.email, "token": token, "headers": {"Authorization": f"Bearer {token}"}}

    return _make


GOOD_PROBLEM = {
    "title": "Hospital outpatient queue management",
    "description": "Patients wait several hours at the outpatient desk because tokens are issued by hand.",
    "details": "We want a simple token and display system that works on low-end hardware.",
    "category": "healthcare",
    "project_type": "paid",
    "timeline": "3-months",
}


@pytest.fixture
def good_problem():
    return dict(GOOD_PROBLEM)


@pytest.fixture
def post_problem(client):
    async def _post(headers, **overrides):
        body = dict(GOOD_PROBLEM)
        body.update(overrides)
        return await client.post("/api/problems", json=body, headers=headers)

    return _post


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
