"""Latency experiment: wall-clock response time of the real HTTP API.

What is measured (all over HTTP, single sequential client on the same machine, one uvicorn worker):
  A. GET /api/problems?q=...&mode={ranked|keyword|category}&limit=20      at corpus sizes N = 100, 1000, 5000
  B. POST /api/problems with abuse detection ON vs OFF                     at a corpus of N = 1000
Protocol: for every condition the API server is started FRESH for each of R = 5 independent runs; 30 warm-up requests are discarded,
then 200 (GET) / 40 (POST) measured requests are recorded. Between-run variation therefore includes server start-up effects.

What this is NOT: there is no network between client and server, no concurrent users, no TLS, no CDN; Postgres runs in Docker Desktop (WSL2)
on the same laptop. The numbers describe THIS software on THIS machine under light load - not production latency, and not the
"generation time" the original manuscript listed (the system has no text-generation component).

Output: experiments/results/raw/latency_requests.csv, latency_environment.json  (analysis: analyze_latency.py)
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import pathlib
import random
import subprocess
import sys
import time

import httpx

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "retrieval"))
from common import env  # noqa: E402

PORT = 18010
RUNS = 5
WARMUP = 30
N_GET = 200
N_POST = 40


def start_server(db_url: str, **extra) -> subprocess.Popen:
    e = env.backend_env(db_url, **extra)
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"],
                            cwd=env.BACKEND, env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=1).status_code == 200:
                return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit("API did not start")


def stop_server(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


async def load_corpus(db_url: str, n: int) -> None:
    """Fill the scratch database with n synthetic problems (direct insert; the corpus is only a workload)."""
    env.use_backend(db_url)
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    from app.models import Problem, ProblemStats, User
    from generate_dataset import generate

    eng = create_async_engine(db_url, poolclass=NullPool)
    S = async_sessionmaker(eng, expire_on_commit=False)
    docs = []
    seed = 1
    while len(docs) < n:                      # concatenate seeded corpora until n documents exist
        docs += generate(seed, n_docs=400)["docs"]
        seed += 1
    docs = docs[:n]
    async with S() as db:
        await db.execute(text("TRUNCATE users, problems, problem_stats RESTART IDENTITY CASCADE"))
        owner = User(name="Corpus owner", email="owner@example.com", poster_type="organization", role="community", is_email_verified=True)
        db.add(owner)
        await db.flush()
        for i, d in enumerate(docs):
            db.add(Problem(id=i + 1, user_id=owner.id, title=d["title"], description=d["description"], category=d["category"],
                           project_type="paid", moderation_status="approved"))
        await db.flush()
        for i in range(n):
            db.add(ProblemStats(problem_id=i + 1, likes=0, comments=0, views=0))
        await db.commit()
        # rows were inserted with explicit ids, which does not advance the sequence: do it now, otherwise the first real INSERT collides
        await db.execute(text("SELECT setval(pg_get_serial_sequence('problems','id'), (SELECT max(id) FROM problems))"))
        await db.execute(text("ANALYZE problems"))
        await db.commit()
    await eng.dispose()


def query_pool(seed: int = 99) -> list:
    from generate_dataset import generate
    return generate(seed)["queries"]


def make_token(db_url: str) -> str:
    env.use_backend(db_url)
    from app.core.security import create_access_token
    return create_access_token(subject="1")


def measure_get(rows: list, n_docs: int, run: int, queries: list) -> None:
    rng = random.Random(1000 + run)
    base = f"http://127.0.0.1:{PORT}/api/problems"
    with httpx.Client(timeout=30) as c:
        for system, mode in (("P_ranked", "ranked"), ("B1_keyword", "keyword"), ("B2_category", "category")):
            for i in range(WARMUP + N_GET):
                q = rng.choice(queries)
                params = {"q": q["text"], "mode": mode, "limit": 20}
                if mode == "category":
                    params["category"] = q["category"]
                t0 = time.perf_counter()
                r = c.get(base, params=params)
                ms = (time.perf_counter() - t0) * 1000
                n_res = len(r.json()) if r.status_code == 200 else -1
                if i >= WARMUP:
                    rows.append({"experiment": "GET", "n_docs": n_docs, "run": run, "system": system, "i": i - WARMUP, "ms": round(ms, 3), "status": r.status_code, "n_results": n_res})


def measure_post(rows: list, run: int, token: str, moderation: bool, rng: random.Random) -> None:
    from generate_dataset import generate
    docs = generate(rng.randint(1000, 10 ** 6), n_docs=80)["docs"]
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(timeout=30) as c:
        for i in range(WARMUP // 3 + N_POST):
            d = docs[i % len(docs)]
            uniq = " ".join(f"{rng.randrange(16 ** 4):04x}" for _ in range(10))          # keep texts unique so none is held as a duplicate
            body = {"title": d["title"][:200], "description": d["description"] + " Ref " + uniq, "category": d["category"], "project_type": "paid"}
            t0 = time.perf_counter()
            r = c.post(f"http://127.0.0.1:{PORT}/api/problems", json=body, headers=headers)
            ms = (time.perf_counter() - t0) * 1000
            if i >= WARMUP // 3:
                rows.append({"experiment": "POST", "n_docs": 1000, "run": run, "system": "moderation_on" if moderation else "moderation_off",
                             "i": i - WARMUP // 3, "ms": round(ms, 3), "status": r.status_code, "n_results": 1 if r.status_code == 201 else 0})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="100,1000,5000")
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--post-only", action="store_true", help="re-measure only the POST experiment; keep GET rows from the existing CSV")
    a = ap.parse_args()
    sizes = [int(x) for x in a.sizes.split(",")]
    url = env.ensure_database("community_exp_latency", fresh=True)
    queries = query_pool()
    rows: list = []
    csv_path = env.RESULTS / "raw" / "latency_requests.csv"
    if a.post_only:
        rows = [r for r in csv.DictReader(open(csv_path, encoding="utf-8")) if r["experiment"] == "GET"]
        for r in rows:
            r["ms"] = float(r["ms"])
        print(f"kept {len(rows)} existing GET measurements")
    for n in ([] if a.post_only else sizes):
        asyncio.run(load_corpus(url, n))
        for run in range(1, a.runs + 1):
            srv = start_server(url)
            try:
                measure_get(rows, n, run, queries)
            finally:
                stop_server(srv)
            print(f"GET  N={n:5d} run {run}/{a.runs} done", flush=True)

    # POST latency with and without abuse detection at N = 1000
    asyncio.run(load_corpus(url, 1000))
    token = make_token(url)
    rng = random.Random(7)
    for run in range(1, a.runs + 1):
        for moderation in (True, False):
            srv = start_server(url, MODERATION_ENABLED="true" if moderation else "false")
            try:
                measure_post(rows, run, token, moderation, rng)
            finally:
                stop_server(srv)
        print(f"POST run {run}/{a.runs} done", flush=True)

    out = env.RESULTS / "raw"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "latency_requests.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if str(r["status"]) not in ("200", "201")]
    if bad:
        print(f"WARNING: {len(bad)} requests returned a non-2xx status (first: {bad[0]}); the analysis will refuse to run")
    info = env.environment_info(url)
    info["experiment"] = {"sizes": sizes, "runs": a.runs, "warmup_requests_discarded": WARMUP, "get_requests_per_run_and_system": N_GET,
                          "post_requests_per_run_and_condition": N_POST, "uvicorn_workers": 1, "client": "httpx sync, keep-alive, sequential, same machine"}
    env.write_json(out / "latency_environment.json", info)
    print("wrote", len(rows), "measurements")


if __name__ == "__main__":
    main()
