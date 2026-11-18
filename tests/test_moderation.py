"""Backend-enforced moderation: held content, administrator queue, audit log, and bypass attempts."""
import pytest

from tests.conftest import GOOD_PROBLEM

TOXIC = {
    "title": "Your useless committee",
    "description": "You are all useless idiots and I will find you, you should die for ignoring this.",
    "details": "Fuck this bullshit council, they are shit.",
}
SPAM = {
    "title": "Make money fast working from home",
    "description": "Buy now!!! Click here for a limited time offer, guaranteed income https://bit.ly/abc https://bit.ly/def https://t.co/x",
}
LEGIT_SCARY_WORDS = {
    "title": "Kill switch for irrigation pumps",
    "description": "Farmers need a remote kill switch to stop the pump when the tank overflows and to attack the water-waste problem.",
}


async def post(client, headers, **over):
    return await client.post("/api/problems", json=dict(GOOD_PROBLEM, **over), headers=headers)


# ───────────────────────────── problems ─────────────────────────────

async def test_clean_problem_is_published_immediately(client, make_user):
    owner = await make_user("community")
    r = await post(client, owner["headers"])
    assert r.status_code == 201 and r.json()["moderation_status"] == "approved"
    assert len((await client.get("/api/problems")).json()) == 1


async def test_legitimate_text_with_alarming_words_is_not_flagged(client, make_user):
    """Guard against keyword-only rejection: 'kill switch', 'attack the problem' must pass."""
    owner = await make_user("community")
    r = await post(client, owner["headers"], **LEGIT_SCARY_WORDS)
    assert r.status_code == 201 and r.json()["moderation_status"] == "approved"


@pytest.mark.parametrize("content", [TOXIC, SPAM], ids=["toxic", "spam"])
async def test_abusive_problem_is_held_and_hidden(client, make_user, content):
    owner, other = await make_user("community"), await make_user("student")
    r = await post(client, owner["headers"], **content)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert r.json()["moderation_status"] == "pending"
    # hidden from the public, from other users, from search/counts
    assert (await client.get("/api/problems")).json() == []
    assert (await client.get(f"/api/problems/{pid}")).status_code == 404
    assert (await client.get(f"/api/problems/{pid}", headers=other["headers"])).status_code == 404
    assert (await client.get("/api/problems", params={"q": "useless money"}, headers=other["headers"])).json() == []
    assert (await client.get("/api/problems/category-counts")).json() == {}
    assert (await client.get("/api/stats/sidebar")).json()["weekly_posts"] == 0
    assert (await client.post(f"/api/problems/{pid}/like", headers=other["headers"])).status_code == 404
    assert (await client.post(f"/api/problems/{pid}/comments", json={"content": "hello there"}, headers=other["headers"])).status_code == 404
    # the author still sees it, flagged
    assert (await client.get(f"/api/problems/{pid}", headers=owner["headers"])).json()["moderation_status"] == "pending"
    assert [p["id"] for p in (await client.get("/api/problems", params={"author_id": owner["id"]}, headers=owner["headers"])).json()] == [pid]


async def test_author_can_see_status_but_not_detector_internals(client, make_user):
    owner = await make_user("community")
    await post(client, owner["headers"], **TOXIC)
    mine = (await client.get("/api/moderation/mine", headers=owner["headers"])).json()
    assert len(mine) == 1 and mine[0]["status"] == "flagged" and mine[0]["content_type"] == "problem"
    assert "risk_score" not in mine[0] and "reasons" not in mine[0]


async def test_admin_queue_review_approve_makes_content_public(client, make_user):
    owner, admin = await make_user("community"), await make_user("admin")
    pid = (await post(client, owner["headers"], **TOXIC)).json()["id"]
    q = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()
    assert len(q) == 1
    rec = q[0]
    assert rec["status"] == "flagged" and rec["content_type"] == "problem" and rec["content_id"] == pid
    assert rec["risk_score"] >= 0.5 and rec["reasons"] and "toxicity" in {r["rule"] for r in rec["reasons"]}
    assert "email" not in rec["author"]

    d = await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "approve", "note": "Venting but not a threat"}, headers=admin["headers"])
    assert d.status_code == 200 and d.json()["status"] == "approved" and d.json()["reviewed_by"] == admin["id"]
    # the decision response itself must already contain the new audit event (regression: it used to be stale)
    assert [e["action"] for e in d.json()["events"]] == ["auto_check", "approve"]
    assert (await client.get(f"/api/problems/{pid}")).status_code == 200          # public now
    assert (await client.get("/api/admin/moderation", headers=admin["headers"])).json() == []


async def test_admin_reject_keeps_it_hidden_and_blocks_editing(client, make_user):
    owner, admin = await make_user("community"), await make_user("admin")
    pid = (await post(client, owner["headers"], **SPAM)).json()["id"]
    rec = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()[0]
    # rejecting needs a reason
    assert (await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "reject"}, headers=admin["headers"])).status_code == 422
    ok = await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "reject", "note": "Commercial spam"}, headers=admin["headers"])
    assert ok.status_code == 200 and ok.json()["status"] == "rejected"
    assert (await client.get(f"/api/problems/{pid}")).status_code == 404
    edit = await client.put(f"/api/problems/{pid}", json={"title": "A perfectly polite title now"}, headers=owner["headers"])
    assert edit.status_code == 403
    mine = (await client.get("/api/moderation/mine", headers=owner["headers"])).json()
    assert mine[0]["status"] == "rejected" and mine[0]["admin_note"] == "Commercial spam"


async def test_request_changes_then_resubmission_goes_back_to_the_queue(client, make_user):
    owner, admin = await make_user("community"), await make_user("admin")
    pid = (await post(client, owner["headers"], **TOXIC)).json()["id"]
    rec = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()[0]
    assert (await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "request_changes"}, headers=admin["headers"])).status_code == 422
    r = await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "request_changes", "note": "Please remove personal attacks"}, headers=admin["headers"])
    assert r.json()["status"] == "changes_requested"
    assert (await client.get(f"/api/problems/{pid}", headers=owner["headers"])).json()["moderation_status"] == "changes_requested"

    # the author cleans the text; a human still has to confirm the fix
    fixed = await client.put(f"/api/problems/{pid}", json={"title": "Council ignores the road repair request", "description": "The council has not responded to our repeated road repair requests.", "details": "Please advise on the process."}, headers=owner["headers"])
    assert fixed.status_code == 200 and fixed.json()["moderation_status"] == "pending"
    again = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()
    assert len(again) == 1 and again[0]["id"] == rec["id"]
    await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "approve"}, headers=admin["headers"])
    assert (await client.get(f"/api/problems/{pid}")).status_code == 200


async def test_audit_log_records_every_decision(client, make_user):
    owner, admin = await make_user("community"), await make_user("admin")
    await post(client, owner["headers"], **TOXIC)
    rec_id = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()[0]["id"]
    await client.post(f"/api/admin/moderation/{rec_id}/decision", json={"action": "reject", "note": "abusive"}, headers=admin["headers"])
    await client.post(f"/api/admin/moderation/{rec_id}/decision", json={"action": "approve", "note": "appeal accepted"}, headers=admin["headers"])
    detail = (await client.get(f"/api/admin/moderation/{rec_id}", headers=admin["headers"])).json()
    trail = [(e["action"], e["actor_id"], e["to_status"]) for e in detail["events"]]
    assert trail == [("auto_check", None, "flagged"), ("reject", admin["id"], "rejected"), ("approve", admin["id"], "approved")]
    assert detail["events"][0]["risk_score"] >= 0.5 and detail["events"][1]["note"] == "abusive"
    # a decision that changes nothing is refused
    assert (await client.post(f"/api/admin/moderation/{rec_id}/decision", json={"action": "approve"}, headers=admin["headers"])).status_code == 409


# ───────────────────────────── cannot be bypassed ─────────────────────────────

async def test_client_cannot_set_moderation_status(client, make_user):
    owner = await make_user("community")
    body = dict(GOOD_PROBLEM, **TOXIC, moderation_status="approved")
    r = await client.post("/api/problems", json=body, headers=owner["headers"])
    assert r.status_code == 201 and r.json()["moderation_status"] == "pending"


async def test_editing_an_approved_problem_into_abuse_is_caught(client, make_user):
    owner = await make_user("community")
    pid = (await post(client, owner["headers"])).json()["id"]
    assert (await client.get(f"/api/problems/{pid}")).status_code == 200
    r = await client.put(f"/api/problems/{pid}", json={"title": TOXIC["title"], "description": TOXIC["description"]}, headers=owner["headers"])
    assert r.status_code == 200 and r.json()["moderation_status"] == "pending"
    assert (await client.get(f"/api/problems/{pid}")).status_code == 404         # pulled from public view


async def test_duplicate_submission_is_flagged(client, make_user):
    a, b = await make_user("community"), await make_user("community")
    assert (await post(client, a["headers"])).json()["moderation_status"] == "approved"
    same_author = await post(client, a["headers"])
    other_author = await post(client, b["headers"])
    assert same_author.json()["moderation_status"] == "pending"
    assert other_author.json()["moderation_status"] == "pending"
    admin = await make_user("admin")
    rec = (await client.get("/api/admin/moderation", headers=admin["headers"])).json()
    assert all("duplicate" in {r["rule"] for r in x["reasons"]} for x in rec)


async def test_legacy_status_values_cannot_be_forged_through_other_routes(client, make_user):
    """PUT must not be a way to flip a held problem to approved either."""
    owner = await make_user("community")
    pid = (await post(client, owner["headers"], **TOXIC)).json()["id"]
    r = await client.put(f"/api/problems/{pid}", json={"moderation_status": "approved"}, headers=owner["headers"])
    # either ignored (200, still pending) or rejected – never approved
    assert (await client.get(f"/api/problems/{pid}")).status_code == 404


# ───────────────────────────── comments & proposals use the same service ─────────────────────────────

async def test_abusive_comment_is_held_and_not_counted(client, make_user):
    owner, other, admin = await make_user("community"), await make_user("student"), await make_user("admin")
    pid = (await post(client, owner["headers"])).json()["id"]
    c = await client.post(f"/api/problems/{pid}/comments", json={"content": "You are a useless idiot, go die you fucking loser"}, headers=other["headers"])
    assert c.status_code == 201 and c.json()["moderation_status"] == "pending"
    assert (await client.get(f"/api/problems/{pid}/comments")).json() == []
    assert len((await client.get(f"/api/problems/{pid}/comments", headers=other["headers"])).json()) == 1   # author sees own
    assert (await client.get(f"/api/problems/{pid}")).json()["stats"]["comments"] == 0

    rec = (await client.get("/api/admin/moderation", params={"content_type": "comment"}, headers=admin["headers"])).json()[0]
    await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "approve"}, headers=admin["headers"])
    assert len((await client.get(f"/api/problems/{pid}/comments")).json()) == 1
    assert (await client.get(f"/api/problems/{pid}")).json()["stats"]["comments"] == 1


async def test_normal_comment_is_visible_and_counted(client, make_user):
    owner, other = await make_user("community"), await make_user("student")
    pid = (await post(client, owner["headers"])).json()["id"]
    c = await client.post(f"/api/problems/{pid}/comments", json={"content": "Our lab has built something similar, happy to help."}, headers=other["headers"])
    assert c.status_code == 201 and c.json()["moderation_status"] == "approved"
    assert (await client.get(f"/api/problems/{pid}")).json()["stats"]["comments"] == 1


async def test_abusive_proposal_is_held_and_invisible_to_experts(client, make_user):
    owner, student, expert, admin = [await make_user(r) for r in ("community", "student", "expert", "admin")]
    pid = (await post(client, owner["headers"])).json()["id"]
    team = (await client.post("/api/teams", json={"name": "Team Spam"}, headers=student["headers"])).json()["id"]
    r = await client.post("/api/proposals", headers=student["headers"], json={
        "problem_id": pid, "team_id": team, "title": "Make money fast",
        "summary": "Buy now!!! Click here for a limited time offer, guaranteed income, work from home.",
        "approach": "Send money by western union as a processing fee to claim your prize https://bit.ly/q https://bit.ly/z",
    })
    assert r.status_code == 201 and r.json()["moderation_status"] == "pending"
    prop = r.json()["id"]
    assert (await client.get("/api/proposals/review-queue", headers=expert["headers"])).json() == []
    assert (await client.get(f"/api/proposals/{prop}", headers=expert["headers"])).status_code == 404
    assert (await client.get(f"/api/proposals/{prop}", headers=owner["headers"])).status_code == 404
    assert (await client.get(f"/api/proposals/{prop}", headers=student["headers"])).status_code == 200      # own team

    rec = (await client.get("/api/admin/moderation", params={"content_type": "proposal"}, headers=admin["headers"])).json()[0]
    await client.post(f"/api/admin/moderation/{rec['id']}/decision", json={"action": "approve"}, headers=admin["headers"])
    assert [p["id"] for p in (await client.get("/api/proposals/review-queue", headers=expert["headers"])).json()] == [prop]


# ───────────────────────────── access control & configuration ─────────────────────────────

async def test_only_admins_can_use_the_moderation_api(client, make_user):
    owner = await make_user("community")
    await post(client, owner["headers"], **TOXIC)
    for role in ("community", "student", "expert"):
        u = await make_user(role)
        assert (await client.get("/api/admin/moderation", headers=u["headers"])).status_code == 403, role
        assert (await client.post("/api/admin/moderation/1/decision", json={"action": "approve"}, headers=u["headers"])).status_code == 403, role
    assert (await client.get("/api/admin/moderation")).status_code in (401, 403)


async def test_threshold_is_configurable(client, make_user, monkeypatch):
    from app.core.config import settings
    owner = await make_user("community")
    monkeypatch.setattr(settings, "MODERATION_FLAG_THRESHOLD", 0.99)
    assert (await post(client, owner["headers"], **TOXIC)).json()["moderation_status"] == "approved"
    monkeypatch.setattr(settings, "MODERATION_FLAG_THRESHOLD", 0.3)
    assert (await post(client, owner["headers"], title="Another one", description="You are a stupid idiot, this council is useless trash.")).json()["moderation_status"] == "pending"


async def test_moderation_can_be_switched_off(client, make_user, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "MODERATION_ENABLED", False)
    owner = await make_user("community")
    assert (await post(client, owner["headers"], **TOXIC)).json()["moderation_status"] == "approved"


async def test_input_validation_still_applies(client, make_user):
    owner = await make_user("community")
    assert (await post(client, owner["headers"], category="not-a-category")).status_code == 422
    assert (await post(client, owner["headers"], project_type="collaboration")).status_code == 422
    assert (await post(client, owner["headers"], title="ab")).status_code == 422
    assert (await post(client, owner["headers"], description="x" * 5001)).status_code == 422
