"""Role management, aggregate analytics (no PII), SUS feedback, rate limiting and the migration-drift guard."""
import os
import subprocess
import sys

import pytest

from app.services.admin_service import sus_score
from tests.conftest import GOOD_PROBLEM, ROOT


def _strings(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


# ───────────────────────────── role management ─────────────────────────────

async def test_admin_can_list_and_change_roles(client, make_user):
    admin, s = await make_user("admin"), await make_user("student", name="Sam Student")
    users = (await client.get("/api/admin/users", headers=admin["headers"])).json()
    assert {u["role"] for u in users} == {"admin", "student"} and all("email" in u for u in users)   # admins may see e-mail
    assert [u["id"] for u in (await client.get("/api/admin/users", params={"role": "student"}, headers=admin["headers"])).json()] == [s["id"]]
    assert len((await client.get("/api/admin/users", params={"q": "sam"}, headers=admin["headers"])).json()) == 1
    r = await client.put(f"/api/admin/users/{s['id']}/role", json={"role": "expert"}, headers=admin["headers"])
    assert r.status_code == 200 and r.json()["role"] == "expert"
    assert (await client.get("/api/auth/me", headers=s["headers"])).json()["role"] == "expert"


async def test_role_management_rules(client, make_user):
    admin, other_admin, s = await make_user("admin"), await make_user("admin"), await make_user("student")
    assert (await client.put(f"/api/admin/users/{admin['id']}/role", json={"role": "student"}, headers=admin["headers"])).status_code == 400   # not yourself
    assert (await client.put(f"/api/admin/users/{s['id']}/role", json={"role": "superuser"}, headers=admin["headers"])).status_code == 422
    assert (await client.put("/api/admin/users/9999/role", json={"role": "expert"}, headers=admin["headers"])).status_code == 404
    assert (await client.put(f"/api/admin/users/{s['id']}/role", json={"role": "admin"}, headers=other_admin["headers"])).status_code == 200


@pytest.mark.parametrize("role", ["community", "student", "expert"])
async def test_non_admins_cannot_use_admin_endpoints(client, make_user, role):
    u, victim = await make_user(role), await make_user("student")
    h = u["headers"]
    assert (await client.get("/api/admin/users", headers=h)).status_code == 403
    assert (await client.put(f"/api/admin/users/{victim['id']}/role", json={"role": "admin"}, headers=h)).status_code == 403
    assert (await client.get("/api/admin/analytics", headers=h)).status_code == 403
    assert (await client.get("/api/admin/feedback/summary", headers=h)).status_code == 403
    # privilege escalation through the profile endpoint does not work either
    await client.put("/api/users/me", json={"role": "admin"}, headers=h)
    assert (await client.get("/api/admin/users", headers=h)).status_code == 403


# ───────────────────────────── analytics ─────────────────────────────

async def test_analytics_are_aggregate_only(client, make_user, post_problem):
    admin, owner, student, expert = [await make_user(r, name=f"Person {r}") for r in ("admin", "community", "student", "expert")]
    pid = (await post_problem(owner["headers"])).json()["id"]
    await client.post(f"/api/problems/{pid}/like", headers=student["headers"])
    await client.post(f"/api/problems/{pid}/comments", json={"content": "I would like to help with this."}, headers=student["headers"])
    team = (await client.post("/api/teams", json={"name": "Analytics Team"}, headers=student["headers"])).json()["id"]
    await client.post("/api/proposals", headers=student["headers"], json={
        "problem_id": pid, "team_id": team, "title": "Token display with Raspberry Pi",
        "summary": "A low-cost token dispenser and display for the outpatient desk, piloted for a month.",
        "approach": "Build a web app, deploy on a Raspberry Pi per desk, pilot four weeks and measure waiting time.",
    })

    a = (await client.get("/api/admin/analytics", headers=admin["headers"])).json()
    assert a["users"]["registered_total"] == 4 and a["users"]["by_role"] == {"admin": 1, "community": 1, "student": 1, "expert": 1}
    assert a["users"]["active_last_7_days"] >= 1                         # authenticated calls stamp last_active_at
    assert a["problems"]["submitted_total"] == 1 and a["problems"]["by_moderation_status"] == {"approved": 1}
    assert a["proposals"]["submitted_total"] == 1 and a["proposals"]["by_status"] == {"submitted": 1}
    assert a["teams"]["total"] == 1 and a["engagement"]["likes_total"] == 1 and a["engagement"]["comments_total"] == 1
    assert "completed_projects" in a["not_measured"]                    # honest about what it cannot count

    blob = list(_strings(a))
    assert not any("@" in s for s in blob), "e-mail address in analytics"
    assert not any(s.startswith("Person ") for s in blob), "a user name leaked into analytics"


# ───────────────────────────── feedback (SUS) ─────────────────────────────

def test_sus_scoring_matches_the_published_formula():
    assert sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100.0          # best possible
    assert sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0.0            # worst possible
    assert sus_score([3] * 10) == 50.0
    assert sus_score([4, 2, 4, 2, 4, 2, 4, 2, 4, 2]) == 75.0
    with pytest.raises(ValueError):
        sus_score([1, 2, 3])


async def test_feedback_submission_and_summary(client, make_user):
    admin, a, b = await make_user("admin"), await make_user("student"), await make_user("community")
    q = (await client.get("/api/feedback/questionnaire")).json()
    assert q["scale"] == "SUS" and len(q["items"]) == 10

    ok = await client.post("/api/feedback", json={"sus_answers": [5, 1, 5, 1, 5, 1, 5, 1, 5, 1], "would_use_again": 5, "comment": "Great"}, headers=a["headers"])
    assert ok.status_code == 201 and ok.json()["sus_score"] == 100.0
    assert (await client.post("/api/feedback", json={"sus_answers": [3] * 10, "would_use_again": 3}, headers=b["headers"])).status_code == 201
    # one response per user per round
    assert (await client.post("/api/feedback", json={"sus_answers": [3] * 10, "would_use_again": 3}, headers=a["headers"])).status_code == 409
    # but a different round is allowed
    assert (await client.post("/api/feedback", json={"sus_answers": [3] * 10, "would_use_again": 3, "round": "pilot-2"}, headers=a["headers"])).status_code == 201
    # validation
    bad = lambda **o: client.post("/api/feedback", json=dict({"sus_answers": [3] * 10, "would_use_again": 3, "round": "x"}, **o), headers=b["headers"])
    assert (await bad(sus_answers=[3] * 9)).status_code == 422
    assert (await bad(sus_answers=[6] + [3] * 9)).status_code == 422
    assert (await bad(would_use_again=0)).status_code == 422
    assert (await client.post("/api/feedback", json={"sus_answers": [3] * 10, "would_use_again": 3})).status_code in (401, 403)

    s = (await client.get("/api/admin/feedback/summary", params={"round": "pilot-1"}, headers=admin["headers"])).json()
    assert s["responses"] == 2 and s["sus_mean"] == 75.0 and s["by_role"]["student"] == {"n": 1, "sus_mean": 100.0}
    assert s["comments"] == ["Great"] and not any("@" in x or "user" in x for x in _strings(s["comments"]))
    empty = (await client.get("/api/admin/feedback/summary", params={"round": "none-yet"}, headers=admin["headers"])).json()
    assert empty["responses"] == 0 and empty["sus_mean"] is None


# ───────────────────────────── rate limiting ─────────────────────────────

async def test_login_is_rate_limited(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    codes = []
    for _ in range(17):
        r = await client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongwrong1"})
        codes.append(r.status_code)
    assert codes[:15] == [401] * 15 and codes[15:] == [429, 429]
    assert "retry-after" in r.headers


async def test_registration_is_rate_limited(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    codes = []
    for i in range(12):
        r = await client.post("/api/auth/register", json={"email": f"rl{i}@example.com", "password": "strongpassword123", "name": "RL", "poster_type": "individual"})
        codes.append(r.status_code)
    assert codes.count(200) == 10 and codes.count(429) == 2


# ───────────────────────────── migrations ─────────────────────────────

def test_models_and_migrations_have_not_drifted():
    """`alembic check` fails if a model change was made without a migration."""
    proc = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=ROOT, capture_output=True, text=True, env=os.environ.copy())
    assert proc.returncode == 0, proc.stdout[-1500:] + proc.stderr[-1500:]
    assert "No new upgrade operations detected" in proc.stdout + proc.stderr
