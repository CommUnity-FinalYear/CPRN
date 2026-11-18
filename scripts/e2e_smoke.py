"""End-to-end smoke test of the whole workflow against a RUNNING API (e.g. the isolated Docker stack).

    python scripts/e2e_smoke.py --base-url http://127.0.0.1:18000 --container community_test_api

It registers users over HTTP, promotes the expert/admin with `python -m app.cli set-role` inside the given container
(the same way an operator would), then walks: post problem -> search -> team -> proposal -> expert review ->
abuse detection -> admin moderation -> feedback -> analytics. It writes only to the database behind --base-url,
using random e-mail addresses, and exits non-zero on the first failed check.
"""
import argparse
import io
import secrets
import subprocess
import sys
import zipfile

import httpx

ok_count = 0


def check(cond, label):
    global ok_count
    if not cond:
        print(f"FAIL  {label}")
        sys.exit(1)
    ok_count += 1
    print(f"ok    {label}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:18000")
    ap.add_argument("--container", required=True, help="API container name, used for `python -m app.cli set-role`")
    a = ap.parse_args()
    run = secrets.token_hex(3)
    c = httpx.Client(base_url=a.base_url, timeout=30)
    pw = "E2e-" + secrets.token_urlsafe(12)
    # unique wording per run: re-running with identical text would (correctly) be held as a duplicate
    uniq = " ".join(secrets.token_hex(3) for _ in range(12))

    def register(role, label):
        r = c.post("/api/auth/register", json={"email": f"e2e-{label}-{run}@example.com", "password": pw, "name": f"E2E {label}", "poster_type": "individual", "role": role})
        assert r.status_code == 200, r.text
        return {"email": r.json()["user"]["email"], "id": r.json()["user"]["id"], "h": {"Authorization": "Bearer " + r.json()["access_token"]}}

    def promote(user, role):
        # MSYS_NO_PATHCONV keeps Git-Bash from rewriting arguments
        out = subprocess.run(["docker", "exec", a.container, "python", "-m", "app.cli", "set-role", "--email", user["email"], "--role", role], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr

    check(c.get("/health").json() == {"status": "healthy"}, "health")
    owner, student, student2, expert, admin = (register("community", "owner"), register("student", "stu1"), register("student", "stu2"),
                                               register("community", "expert"), register("community", "admin"))
    promote(expert, "expert")
    promote(admin, "admin")
    check(c.get("/api/auth/me", headers=expert["h"]).json()["role"] == "expert", "CLI promoted expert (role read live from DB)")
    check(c.post("/api/auth/register", json={"email": f"x{run}@example.com", "password": pw, "name": "X", "poster_type": "individual", "role": "admin"}).status_code == 422, "cannot self-register as admin")

    prob = {"title": f"Outpatient queue management {run}", "description": f"Patients wait for hours at the outpatient desk because tokens are handed out manually. Reference {uniq}.",
            "details": f"A simple token display that works on low-end hardware. Notes {uniq}.", "category": "healthcare", "project_type": "paid", "timeline": "3-months"}
    r = c.post("/api/problems", json=prob, headers=owner["h"])
    check(r.status_code == 201 and r.json()["moderation_status"] == "approved", "clean problem published")
    pid = r.json()["id"]
    check(c.post("/api/problems", json=prob, headers=student["h"]).status_code == 403, "student cannot post problems")

    hits = c.get("/api/problems", params={"q": "patient queues"}).json()
    check(any(p["id"] == pid for p in hits), "stemmed relevance search finds it ('patient queues' -> 'Patients ... queue')")
    check("email" not in str(c.get("/api/problems").json()), "public feed contains no e-mail addresses")

    bad = c.post("/api/problems", json=dict(prob, title=f"Useless idiots {run}", description="You are all useless idiots, I will find you, you should die."), headers=owner["h"])
    check(bad.status_code == 201 and bad.json()["moderation_status"] == "pending", "abusive problem held for review")
    check(c.get(f"/api/problems/{bad.json()['id']}").status_code == 404, "held problem is not public")
    q = c.get("/api/admin/moderation", headers=admin["h"]).json()
    check(len(q) >= 1 and q[0]["reasons"], "admin queue lists it with reasons")
    d = c.post(f"/api/admin/moderation/{q[0]['id']}/decision", json={"action": "reject", "note": "abusive"}, headers=admin["h"])
    check(d.status_code == 200 and [e["action"] for e in d.json()["events"]] == ["auto_check", "reject"], "admin rejection logged in audit trail")

    team = c.post("/api/teams", json={"name": f"Team {run}"}, headers=student["h"]).json()["id"]
    check(c.post(f"/api/teams/{team}/members", json={"user_id": student2["id"]}, headers=student["h"]).status_code == 200, "team member added")
    prop = {"problem_id": pid, "team_id": team, "title": "Raspberry Pi token display", "summary": f"A low-cost token dispenser and wall display for the outpatient desk. Ref {uniq}.",
            "approach": f"Build a small web app, deploy it on a Raspberry Pi at each desk, pilot four weeks and measure waiting time. Plan {uniq}."}
    r = c.post("/api/proposals", json=prop, headers=student2["h"])
    check(r.status_code == 201 and r.json()["status"] == "submitted", "structured proposal submitted by a team member")
    ppid = r.json()["id"]
    scores = {"feasibility": 4, "technical_quality": 4, "impact": 5, "implementation": 4, "feedback": "Solid plan, please add a risk section."}
    check(c.post(f"/api/proposals/{ppid}/reviews", json=dict(scores, decision="approve"), headers=student["h"]).status_code == 403, "student cannot review")
    check(c.post(f"/api/proposals/{ppid}/reviews", json=dict(scores, decision="request_changes"), headers=expert["h"]).json()["status"] == "changes_requested", "expert requests changes")
    check(c.put(f"/api/proposals/{ppid}", json={"approach": "Updated approach including a risk register and a mitigation plan for each risk."}, headers=student["h"]).json()["revision"] == 2, "team revises (revision 2)")
    r = c.post(f"/api/proposals/{ppid}/reviews", json=dict(scores, decision="approve"), headers=expert["h"])
    check(r.status_code == 201 and r.json()["status"] == "approved" and len(r.json()["reviews"]) == 2, "expert approves; review history has 2 entries")

    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    up = c.post("/api/upload", files={"file": ("a.png", png, "image/png")}, headers=owner["h"])
    check(up.status_code == 200 and up.json()["url"].endswith(".png"), "valid image upload")
    check(c.post("/api/upload", files={"file": ("a.png", b"<script>alert(1)</script>", "image/png")}, headers=owner["h"]).status_code == 400, "HTML disguised as PNG rejected")
    got = c.get(up.json()["url"])
    check(got.status_code == 200 and got.headers.get("x-content-type-options") == "nosniff", "upload served with nosniff")

    check(c.post(f"/api/problems/{pid}/like", headers=student["h"]).json() == {"likes": 1, "liked": True}, "like")
    check(c.post(f"/api/problems/{pid}/like", headers=student["h"]).json() == {"likes": 0, "liked": False}, "second click un-likes (no inflation)")

    fb = c.post("/api/feedback", json={"sus_answers": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2], "would_use_again": 4}, headers=student["h"])
    check(fb.status_code == 201 and fb.json()["sus_score"] == 75.0, "SUS feedback scored")
    an = c.get("/api/admin/analytics", headers=admin["h"]).json()
    check(an["users"]["registered_total"] >= 5 and "@" not in str(an), "analytics are aggregate-only (no e-mail addresses)")
    check(c.get("/api/admin/analytics", headers=owner["h"]).status_code == 403, "analytics are admin-only")

    print(f"\nALL {ok_count} END-TO-END CHECKS PASSED against {a.base_url}")


if __name__ == "__main__":
    main()
