"""Retrieval experiment: compare CommUnity's relevance-ranked search with two simple baselines.

Systems (all executed through the REAL backend service `problem_service.get_problems` on PostgreSQL):
  B1   keyword            any query word occurs (substring, case-insensitive) in title/description/details, newest first
  B1c  keyword + category the same, restricted to the category the user selected
  B2   category           every problem in the selected category, newest first (the query text is ignored)
  P    ranked             PostgreSQL full-text search, stemmed, weighted fields, ts_rank_cd relevance order   (proposed)
  Pc   ranked + category  the same, restricted to the selected category                                       (proposed)

Protocol: for each of N independent runs (= dataset seeds) a fresh synthetic corpus (400 problems, 45 latent topics) is
generated and loaded into an empty database; 135 labelled queries are executed against every system and the top-10 lists
are scored. The "selected category" is the query's true category (i.e. the user picks the right category) - an assumption
that favours B2/B1c/Pc and is stated in the report.

Outputs  experiments/results/raw/retrieval_per_query.csv   (one row per run x query x system - raw observations)
         experiments/data/retrieval/seed_XX.json           (the generated datasets)
         experiments/results/raw/retrieval_environment.json
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))                       # experiments/
from common import env  # noqa: E402

K = 10
SYSTEMS = {
    "B1_keyword":            dict(mode="keyword",  use_category=False),
    "B1c_keyword+category":  dict(mode="keyword",  use_category=True),
    "B2_category":           dict(mode="category", use_category=True),
    "P_ranked":              dict(mode="ranked",   use_category=False),
    "Pc_ranked+category":    dict(mode="ranked",   use_category=True),
}


def metrics(ranked_topics: list, ranked_cats: list, topic: str, cat: str, n_relevant: int) -> dict:
    """ranked_* are the topic / category of each returned problem (rank order, length <= K)."""
    rel = [1 if t == topic else 0 for t in ranked_topics]
    grade = [2 if t == topic else (1 if c == cat else 0) for t, c in zip(ranked_topics, ranked_cats)]
    p5 = sum(rel[:5]) / 5
    p10 = sum(rel[:10]) / 10
    recall = sum(rel[:K]) / n_relevant if n_relevant else 0.0
    rr = next((1 / (i + 1) for i, r in enumerate(rel) if r), 0.0)
    hits, ap = 0, 0.0
    for i, r in enumerate(rel):
        if r:
            hits += 1
            ap += hits / (i + 1)
    ap = ap / min(n_relevant, K) if n_relevant else 0.0
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grade))
    return {"precision@5": p5, "precision@10": p10, "recall@10": recall, "mrr": rr, "map@10": ap, "ndcg@10": dcg,
            "returned": len(rel), "zero_result": 1 if not rel else 0}


def ideal_dcg(n_rel_topic: int, n_rel_cat_other: int) -> float:
    grades = [2] * min(n_rel_topic, K)
    grades += [1] * max(0, min(n_rel_cat_other, K - len(grades)))
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades))


async def run(seeds: list[int], db_name: str, n_docs: int) -> None:
    url = env.ensure_database(db_name, fresh=True)
    env.use_backend(url)
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    from app.models import Problem, ProblemStats, User
    from app.services import problem_service
    sys.path.insert(0, str(HERE))
    from generate_dataset import generate

    engine = create_async_engine(url, poolclass=NullPool)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    out_dir = env.RESULTS / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    (env.DATA / "retrieval").mkdir(parents=True, exist_ok=True)
    rows = []
    t0 = time.time()
    for n, seed in enumerate(seeds, 1):
        ds = generate(seed, n_docs=n_docs)
        env.write_json(env.DATA / "retrieval" / f"seed_{seed:02d}.json", ds)

        async with Session() as db:
            await db.execute(text("TRUNCATE users, problems, problem_stats RESTART IDENTITY CASCADE"))
            owner = User(name="Corpus owner", email="owner@example.com", poster_type="organization", role="community", is_email_verified=True)
            db.add(owner)
            await db.flush()
            # Rows are inserted directly (moderation_status='approved'): this experiment measures RETRIEVAL, not moderation.
            for i, d in enumerate(ds["docs"]):
                db.add(Problem(id=i + 1, user_id=owner.id, title=d["title"], description=d["description"], details=None,
                               category=d["category"], project_type="paid", moderation_status="approved"))
            await db.flush()
            for i in range(len(ds["docs"])):
                db.add(ProblemStats(problem_id=i + 1, likes=0, comments=0, views=0))
            await db.commit()
            # make "newest first" deterministic and equal to descending doc id
            await db.execute(text("UPDATE problems SET created_at = now() - (interval '1 minute') * (:n - id)").bindparams(n=len(ds["docs"])))
            await db.commit()

        by_topic, by_cat = {}, {}
        for d in ds["docs"]:
            by_topic[d["topic"]] = by_topic.get(d["topic"], 0) + 1
            by_cat[d["category"]] = by_cat.get(d["category"], 0) + 1
        topic_of = {d["id"] + 1: (d["topic"], d["category"]) for d in ds["docs"]}

        async with Session() as db:
            for q in ds["queries"]:
                n_rel = by_topic[q["topic"]]
                n_cat_other = by_cat[q["category"]] - n_rel
                idcg = ideal_dcg(n_rel, n_cat_other)
                for sysname, cfg in SYSTEMS.items():
                    res = await problem_service.get_problems(
                        db, viewer=None, q=q["text"], category=q["category"] if cfg["use_category"] else None,
                        mode=cfg["mode"], limit=K)
                    ids = [p.id for p in res]
                    m = metrics([topic_of[i][0] for i in ids], [topic_of[i][1] for i in ids], q["topic"], q["category"], n_rel)
                    m["ndcg@10"] = m["ndcg@10"] / idcg if idcg else 0.0
                    rows.append({"seed": seed, "query_id": q["id"], "topic": q["topic"], "style": q["style"], "system": sysname,
                                 "n_relevant": n_rel, "ranked_ids": json.dumps(ids), **m})
        print(f"run {n:2d}/{len(seeds)} (seed {seed}) done  [{time.time() - t0:5.1f}s]", flush=True)

    with open(out_dir / "retrieval_per_query.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    info = env.environment_info(url)
    info["experiment"] = {"seeds": seeds, "n_docs": n_docs, "k": K, "systems": list(SYSTEMS), "database": db_name}
    env.write_json(out_dir / "retrieval_environment.json", info)
    await engine.dispose()
    print(f"wrote {len(rows)} rows -> {out_dir / 'retrieval_per_query.csv'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=30, help="number of independent runs (dataset seeds 1..N)")
    ap.add_argument("--docs", type=int, default=400)
    ap.add_argument("--db", default="community_exp_retrieval")
    a = ap.parse_args()
    asyncio.run(run(list(range(1, a.runs + 1)), a.db, a.docs))
