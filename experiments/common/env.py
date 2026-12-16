"""Shared plumbing: locate the backend, build the isolated experiment database, capture the test environment."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import platform
import subprocess
import sys
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parents[2]          # C:\Downloads\CPRN
BACKEND = ROOT / "cprn-backend"
EXPERIMENTS = ROOT / "experiments"
RESULTS = EXPERIMENTS / "results"
DATA = EXPERIMENTS / "data"


def _read_env_file(path: pathlib.Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def base_database_url() -> str:
    """URL of the ISOLATED community_test Postgres (127.0.0.1:15444). Never any other server."""
    url = os.environ.get("TEST_DATABASE_URL") or _read_env_file(BACKEND / ".env.community_test").get("TEST_DATABASE_URL")
    if not url:
        raise SystemExit("TEST_DATABASE_URL missing - run cprn-backend/scripts/make_test_env.py and start the isolated stack")
    p = urlparse(url)
    if p.hostname not in ("127.0.0.1", "localhost") or p.port != 15444:
        raise SystemExit(f"refusing to use {p.hostname}:{p.port} - experiments only run against the isolated stack on 127.0.0.1:15444")
    return url


def db_url(db_name: str) -> str:
    return base_database_url().rsplit("/", 1)[0] + "/" + db_name


def _sync_dsn(url: str) -> str:
    p = urlparse(url.replace("+asyncpg", ""))
    return f"host={p.hostname} port={p.port} user={p.username} password={p.password} dbname={p.path.lstrip('/')}"


def ensure_database(db_name: str, *, fresh: bool = False) -> str:
    """Create (or recreate) a scratch database in the isolated server and migrate it to head. Returns its asyncpg URL."""
    import psycopg2

    if not db_name.startswith("community_exp") :
        raise SystemExit("experiment databases must be named community_exp*")
    conn = psycopg2.connect(_sync_dsn(base_database_url()))
    conn.autocommit = True
    with conn.cursor() as cur:
        if fresh:
            cur.execute(f'DROP DATABASE IF EXISTS "{db_name}"')
        cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db_name,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{db_name}"')
    conn.close()
    url = db_url(db_name)
    env = backend_env(url)
    proc = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("alembic upgrade head failed:\n" + proc.stderr[-1500:])
    return url


def backend_env(database_url: str, **extra) -> dict:
    """Environment for running backend code against `database_url` with every third-party credential blanked."""
    env = os.environ.copy()
    env.update(
        DATABASE_URL=database_url, SECRET_KEY="experiment-secret-key-not-used-elsewhere-0123456789", ENVIRONMENT="test",
        RESEND_API_KEY="", GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="", GOOGLE_REDIRECT_URI="",
        RATE_LIMIT_ENABLED="false", REQUIRE_EMAIL_VERIFICATION="false", MODERATION_ENABLED="true",
        UPLOAD_DIR=str(EXPERIMENTS / ".exp_uploads"), ENABLE_TEST_LOGIN_PAGE="false",
    )
    env.update({k: str(v) for k, v in extra.items()})
    return env


def use_backend(database_url: str, **extra) -> None:
    """Make `import app...` work in this process, configured for `database_url`."""
    os.environ.update(backend_env(database_url, **extra))
    os.chdir(BACKEND)                       # pydantic settings look for .env relative to cwd (env vars override it)
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))


def sha256_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _powershell(expr: str) -> str:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", expr], capture_output=True, text=True, timeout=30)
        return out.stdout.strip()
    except Exception:
        return ""


def environment_info(database_url: str | None = None) -> dict:
    """Hardware/software configuration recorded next to every result set."""
    import importlib.metadata as md
    from datetime import datetime, timezone

    pkgs = {}
    for name in ("fastapi", "starlette", "SQLAlchemy", "asyncpg", "alembic", "pydantic", "numpy", "scipy", "matplotlib", "uvicorn", "httpx"):
        try:
            pkgs[name] = md.version(name)
        except md.PackageNotFoundError:
            pass
    info = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "cpu_model": _powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name") or platform.processor(),
        "logical_cpus": os.cpu_count(),
        "ram_gb": round(int(_powershell("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory") or 0) / 1024**3, 1),
        "python": sys.version.split()[0],
        "packages": pkgs,
        "docker_version": subprocess.run(["docker", "--version"], capture_output=True, text=True).stdout.strip(),
        "postgres_container_image": "postgres:15-alpine (Docker Desktop, WSL2 backend, isolated project community_test)",
        "code_sha256": {
            "app/services/abuse_detector.py": sha256_of(BACKEND / "app/services/abuse_detector.py"),
            "app/services/problem_service.py": sha256_of(BACKEND / "app/services/problem_service.py"),
            "app/services/moderation_service.py": sha256_of(BACKEND / "app/services/moderation_service.py"),
        },
    }
    if database_url:
        import psycopg2
        conn = psycopg2.connect(_sync_dsn(database_url))
        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            info["postgres_version"] = cur.fetchone()[0]
        conn.close()
    return info


def write_json(path: pathlib.Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
