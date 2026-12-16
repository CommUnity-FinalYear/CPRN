"""Role-based authorization, teams, structured proposals and the expert review workflow."""
import pytest

PROPOSAL = {
    "title": "Token display system built on a Raspberry Pi",
    "summary": "A low-cost token dispenser and wall display so patients know when to approach the desk.",
    "approach": "We will build a small web app, deploy it on a Raspberry Pi per desk, pilot it for four weeks and measure waiting time.",
    "timeline": "3-months",
    "budget": 40000,
}
DIFFERENT = {
    "title": "SMS based appointment slots with a missed-visit follow up",
    "summary": "Patients book a time slot by text message and receive reminders, cutting crowding at the outpatient desk.",
    "approach": "Integrate with the existing registration database, add a feature phone friendly booking flow and evaluate no-show rates.",
}
SCORES = {"feasibility": 4, "technical_quality": 4, "impact": 5, "implementation": 4, "feedback": "Solid plan with a clear pilot."}


class World:
    """community owner + problem, two students (one team each), an expert, an admin (attributes set by the fixture)."""


@pytest.fixture
async def world(client, make_user, post_problem):
    w = World()
    w.owner = await make_user("community")
    w.s1, w.s2, w.outsider = await make_user("student"), await make_user("student"), await make_user("student")
    w.expert, w.admin = await make_user("expert"), await make_user("admin")
    w.problem_id = (await post_problem(w.owner["headers"])).json()["id"]
    w.team1 = (await client.post("/api/teams", json={"name": "Team One"}, headers=w.s1["headers"])).json()["id"]
    w.team2 = (await client.post("/api/teams", json={"name": "Team Two"}, headers=w.s2["headers"])).json()["id"]
    return w


async def submit(client, w, student="s1", team="team1", **over):
    body = dict(PROPOSAL, problem_id=w.problem_id, team_id=getattr(w, team))
    body.update(over)
    return await client.post("/api/proposals", json=body, headers=getattr(w, student)["headers"])


# ───────────────────────────── role gating ─────────────────────────────

async def test_only_community_and_admin_can_post_problems(client, make_user, good_problem):
    assert (await client.post("/api/problems", json=good_problem, headers=(await make_user("community"))["headers"])).status_code == 201
    assert (await client.post("/api/problems", json=good_problem, headers=(await make_user("admin"))["headers"])).status_code == 201
    for role in ("student", "expert"):
        r = await client.post("/api/problems", json=good_problem, headers=(await make_user(role))["headers"])
        assert r.status_code == 403, role


async def test_only_students_can_create_teams(client, make_user):
    for role in ("community", "expert", "admin"):
        u = await make_user(role)
        assert (await client.post("/api/teams", json={"name": "Nope"}, headers=u["headers"])).status_code == 403, role
    s = await make_user("student")
    r = await client.post("/api/teams", json={"name": "Dream Team"}, headers=s["headers"])
    assert r.status_code == 201 and r.json()["leader_id"] == s["id"] and len(r.json()["members"]) == 1
    assert (await client.post("/api/teams", json={"name": "x"}, headers=s["headers"])).status_code == 422
    assert (await client.post("/api/teams", json={"name": "Anon"})).status_code in (401, 403)


async def test_team_membership_rules(client, make_user, world):
    w = world
    # leader adds a student
    r = await client.post(f"/api/teams/{w.team1}/members", json={"user_id": w.outsider["id"]}, headers=w.s1["headers"])
    assert r.status_code == 200 and len(r.json()["members"]) == 2
    # duplicates / non-leader / non-student / unknown id
    assert (await client.post(f"/api/teams/{w.team1}/members", json={"user_id": w.outsider["id"]}, headers=w.s1["headers"])).status_code == 409
    assert (await client.post(f"/api/teams/{w.team1}/members", json={"user_id": w.s2["id"]}, headers=w.outsider["headers"])).status_code == 403
    assert (await client.post(f"/api/teams/{w.team1}/members", json={"user_id": w.expert["id"]}, headers=w.s1["headers"])).status_code == 404
    assert (await client.post(f"/api/teams/{w.team1}/members", json={"user_id": 99999}, headers=w.s1["headers"])).status_code == 404
    # a non-member cannot view the team; the expert can
    assert (await client.get(f"/api/teams/{w.team2}", headers=w.s1["headers"])).status_code == 404
    assert (await client.get(f"/api/teams/{w.team1}", headers=w.expert["headers"])).status_code == 200
    mine = (await client.get("/api/teams/mine", headers=w.outsider["headers"])).json()
    assert [t["id"] for t in mine] == [w.team1]


async def test_student_search_exposes_only_public_fields(client, make_user, world):
    w = world
    found = await client.get("/api/teams/student-search", params={"q": "student"}, headers=w.s1["headers"])
    assert found.status_code == 200 and len(found.json()) >= 2
    assert all(set(u) <= {"id", "name", "poster_type", "org_name", "avatar_url", "role", "created_at"} for u in found.json())
    assert all(u["role"] == "student" for u in found.json())
    assert (await client.get("/api/teams/student-search", params={"q": "s"}, headers=w.s1["headers"])).status_code == 422
    assert (await client.get("/api/teams/student-search", params={"q": "student"}, headers=w.owner["headers"])).status_code == 403


# ───────────────────────────── submitting proposals ─────────────────────────────

async def test_student_team_member_can_submit_structured_proposal(client, world):
    r = await submit(client, world)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "submitted" and p["moderation_status"] == "approved" and p["revision"] == 1
    assert p["team"]["name"] == "Team One" and p["problem"]["id"] == world.problem_id and p["reviews"] == []


async def test_proposal_submission_authorization(client, world):
    w = world
    assert (await submit(client, w, student="owner", team="team1")).status_code == 403        # community cannot
    assert (await client.post("/api/proposals", json=dict(PROPOSAL, problem_id=w.problem_id, team_id=w.team1), headers=w.expert["headers"])).status_code == 403
    assert (await submit(client, w, student="s2", team="team1")).status_code == 403            # not in that team
    assert (await submit(client, w, problem_id=99999)).status_code == 404
    assert (await submit(client, w, title="x")).status_code == 422
    assert (await client.post("/api/proposals", json=dict(PROPOSAL, problem_id=w.problem_id, team_id=w.team1))).status_code in (401, 403)


async def test_one_proposal_per_team_per_problem(client, world):
    assert (await submit(client, world)).status_code == 201
    assert (await submit(client, world, title="A different title for the same team")).status_code == 409


# ───────────────────────────── visibility ─────────────────────────────

async def test_proposal_visibility(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    ok = lambda who: client.get(f"/api/proposals/{pid}", headers=who["headers"])
    assert (await ok(w.s1)).status_code == 200            # own team
    assert (await ok(w.owner)).status_code == 200         # the problem's author
    assert (await ok(w.expert)).status_code == 200
    assert (await ok(w.admin)).status_code == 200
    assert (await ok(w.s2)).status_code == 404            # a competing team must not see it
    assert (await ok(w.outsider)).status_code == 404

    by_problem = lambda who: client.get("/api/proposals", params={"problem_id": w.problem_id}, headers=who["headers"])
    assert len((await by_problem(w.s1)).json()) == 1 and len((await by_problem(w.owner)).json()) == 1
    assert (await by_problem(w.s2)).json() == [] and (await by_problem(w.outsider)).json() == []


async def test_other_community_user_cannot_see_proposals_of_someone_elses_problem(client, make_user, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    stranger = await make_user("community")
    assert (await client.get(f"/api/proposals/{pid}", headers=stranger["headers"])).status_code == 404
    assert (await client.get("/api/proposals", params={"problem_id": w.problem_id}, headers=stranger["headers"])).json() == []


# ───────────────────────────── expert review ─────────────────────────────

async def test_only_experts_can_review(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    body = dict(SCORES, decision="approve")
    for who in (w.s1, w.s2, w.owner, w.admin):
        r = await client.post(f"/api/proposals/{pid}/reviews", json=body, headers=who["headers"])
        assert r.status_code == 403, who
    assert (await client.post(f"/api/proposals/{pid}/reviews", json=body)).status_code in (401, 403)
    r = await client.post(f"/api/proposals/{pid}/reviews", json=body, headers=w.expert["headers"])
    assert r.status_code == 201


async def test_expert_approval_with_scores_feedback_and_history(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    r = await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])
    assert r.status_code == 201
    p = r.json()
    assert p["status"] == "approved"
    assert len(p["reviews"]) == 1
    rev = p["reviews"][0]
    assert rev["decision"] == "approve" and rev["proposal_revision"] == 1 and rev["feedback"] == SCORES["feedback"]
    assert rev["overall_score"] == pytest.approx((4 + 4 + 5 + 4) / 4)          # equal weights by default
    assert rev["reviewer"]["id"] == w.expert["id"] and "email" not in rev["reviewer"]
    # an approved proposal is no longer awaiting review
    assert (await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="reject"), headers=w.expert["headers"])).status_code == 409


async def test_review_validation(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    hdr = w.expert["headers"]
    post = lambda **o: client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="approve", **o), headers=hdr)
    assert (await post(feasibility=0)).status_code == 422
    assert (await post(impact=6)).status_code == 422
    assert (await post(feedback="short")).status_code == 422
    r = await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="maybe"), headers=hdr)
    assert r.status_code == 422
    # a weighted score below 3/5 cannot be approved
    low = await post(feasibility=1, technical_quality=2, impact=2, implementation=2)
    assert low.status_code == 422 and "cannot be approved" in low.json()["detail"]


async def test_reject_is_terminal_and_logged(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    r = await client.post(
        f"/api/proposals/{pid}/reviews",
        json=dict(SCORES, decision="reject", feasibility=1, feedback="Not feasible with this budget."), headers=w.expert["headers"],
    )
    assert r.status_code == 201 and r.json()["status"] == "rejected"
    edit = await client.put(f"/api/proposals/{pid}", json={"summary": "A completely rewritten summary of the idea."}, headers=w.s1["headers"])
    assert edit.status_code == 409


async def test_request_changes_revise_resubmit_keeps_full_history(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    r1 = await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="request_changes", feedback="Please add a risk section."), headers=w.expert["headers"])
    assert r1.json()["status"] == "changes_requested"
    # while changes are pending the expert queue no longer contains it
    assert (await client.get("/api/proposals/review-queue", headers=w.expert["headers"])).json() == []

    rev = await client.put(f"/api/proposals/{pid}", json={"approach": "Updated approach with a full risk register and mitigation plan."}, headers=w.s1["headers"])
    assert rev.status_code == 200 and rev.json()["revision"] == 2 and rev.json()["status"] == "submitted"
    assert [p["id"] for p in (await client.get("/api/proposals/review-queue", headers=w.expert["headers"])).json()] == [pid]

    r2 = await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])
    assert r2.status_code == 201
    history = r2.json()["reviews"]
    assert [(h["proposal_revision"], h["decision"]) for h in history] == [(1, "request_changes"), (2, "approve")]
    assert r2.json()["status"] == "approved"


async def test_at_most_one_approved_proposal_per_problem(client, world):
    w = world
    p1 = (await submit(client, w)).json()["id"]
    p2 = (await submit(client, w, student="s2", team="team2", **DIFFERENT)).json()["id"]
    assert (await client.post(f"/api/proposals/{p1}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])).status_code == 201
    r = await client.post(f"/api/proposals/{p2}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])
    assert r.status_code == 409 and "already been approved" in r.json()["detail"]


async def test_withdraw_and_edit_authorization(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    assert (await client.put(f"/api/proposals/{pid}", json={"title": "Hijacked title by a rival"}, headers=w.s2["headers"])).status_code == 404
    assert (await client.post(f"/api/proposals/{pid}/withdraw", headers=w.s2["headers"])).status_code == 404
    assert (await client.put(f"/api/proposals/{pid}", json={}, headers=w.s1["headers"])).status_code == 422
    r = await client.post(f"/api/proposals/{pid}/withdraw", headers=w.s1["headers"])
    assert r.status_code == 200 and r.json()["status"] == "withdrawn"
    assert (await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])).status_code == 409


async def test_review_queue_is_expert_only(client, world):
    w = world
    await submit(client, w)
    assert len((await client.get("/api/proposals/review-queue", headers=w.expert["headers"])).json()) == 1
    for who in (w.s1, w.owner, w.admin):
        assert (await client.get("/api/proposals/review-queue", headers=who["headers"])).status_code == 403


async def test_my_proposals_lists_team_proposals_with_review_feedback(client, world):
    w = world
    pid = (await submit(client, w)).json()["id"]
    await client.post(f"/api/proposals/{pid}/reviews", json=dict(SCORES, decision="request_changes", feedback="Add a budget breakdown."), headers=w.expert["headers"])
    mine = (await client.get("/api/proposals/mine", headers=w.s1["headers"])).json()
    assert len(mine) == 1 and mine[0]["status"] == "changes_requested" and mine[0]["reviews"][0]["feedback"] == "Add a budget breakdown."
    assert (await client.get("/api/proposals/mine", headers=w.s2["headers"])).json() == []
    assert (await client.get("/api/proposals/mine", headers=w.owner["headers"])).status_code == 403


async def test_role_change_takes_effect_immediately(client, world):
    """Roles are read from the database on every request, not baked into the token."""
    w = world
    pid = (await submit(client, w)).json()["id"]
    body = dict(SCORES, decision="approve")
    assert (await client.post(f"/api/proposals/{pid}/reviews", json=body, headers=w.s2["headers"])).status_code == 403
    r = await client.put(f"/api/admin/users/{w.s2['id']}/role", json={"role": "expert"}, headers=w.admin["headers"])
    assert r.status_code == 200
    assert (await client.post(f"/api/proposals/{pid}/reviews", json=body, headers=w.s2["headers"])).status_code == 201


async def test_copied_proposal_from_another_team_is_held_for_moderation(client, world):
    """Cross-team copying is caught by duplicate detection: the copy is held and invisible to experts."""
    w = world
    first = (await submit(client, w)).json()
    copy = await submit(client, w, student="s2", team="team2")          # identical text, different team
    assert copy.status_code == 201
    assert copy.json()["moderation_status"] == "pending"
    queue = (await client.get("/api/proposals/review-queue", headers=w.expert["headers"])).json()
    assert [p["id"] for p in queue] == [first["id"]]
    r = await client.post(f"/api/proposals/{copy.json()['id']}/reviews", json=dict(SCORES, decision="approve"), headers=w.expert["headers"])
    assert r.status_code == 404 or r.status_code == 409          # not even visible to the expert
