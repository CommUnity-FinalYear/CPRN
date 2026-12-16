"""Per-user likes (was: unbounded +1), follow counting, and e-mail privacy on public endpoints."""
import pytest


def _walk(obj):
    """Yield every key and every string value in a JSON structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)
    elif isinstance(obj, str):
        yield obj


async def _problem(client, post_problem, owner):
    r = await post_problem(owner["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ───────────────────────────── likes ─────────────────────────────

async def test_like_is_once_per_user_and_toggles(client, make_user, post_problem):
    owner, a, b = await make_user("community"), await make_user("student"), await make_user("student")
    pid = await _problem(client, post_problem, owner)

    r1 = await client.post(f"/api/problems/{pid}/like", headers=a["headers"])
    assert r1.json() == {"likes": 1, "liked": True}
    # liking again is a toggle (UNLIKE), not a second like – the audited bug was an unbounded +1
    r2 = await client.post(f"/api/problems/{pid}/like", headers=a["headers"])
    assert r2.json() == {"likes": 0, "liked": False}
    # many alternating calls can never exceed one like per user
    for _ in range(5):
        await client.post(f"/api/problems/{pid}/like", headers=a["headers"])
    assert (await client.get(f"/api/problems/{pid}")).json()["stats"]["likes"] == 1   # 5 toggles from 0 -> 1
    r3 = await client.post(f"/api/problems/{pid}/like", headers=b["headers"])
    assert r3.json() == {"likes": 2, "liked": True}


async def test_liked_by_me_reflects_the_viewer(client, make_user, post_problem):
    owner, a, b = await make_user("community"), await make_user("student"), await make_user("student")
    pid = await _problem(client, post_problem, owner)
    await client.post(f"/api/problems/{pid}/like", headers=a["headers"])

    as_a = (await client.get("/api/problems", headers=a["headers"])).json()[0]
    as_b = (await client.get("/api/problems", headers=b["headers"])).json()[0]
    anon = (await client.get("/api/problems")).json()[0]
    assert as_a["liked_by_me"] is True and as_b["liked_by_me"] is False and anon["liked_by_me"] is False
    assert (await client.get(f"/api/problems/{pid}", headers=a["headers"])).json()["liked_by_me"] is True


async def test_like_requires_login_and_existing_problem(client, make_user, post_problem):
    owner = await make_user("community")
    pid = await _problem(client, post_problem, owner)
    assert (await client.post(f"/api/problems/{pid}/like")).status_code in (401, 403)
    assert (await client.post("/api/problems/99999/like", headers=owner["headers"])).status_code == 404


async def test_concurrent_likes_do_not_double_count(client, make_user, post_problem):
    import asyncio
    owner, a = await make_user("community"), await make_user("student")
    pid = await _problem(client, post_problem, owner)
    # 6 simultaneous toggles by the same user -> even number -> ends unliked, never negative / never > 1
    res = await asyncio.gather(*[client.post(f"/api/problems/{pid}/like", headers=a["headers"]) for _ in range(6)])
    assert all(r.status_code == 200 for r in res)
    likes = (await client.get(f"/api/problems/{pid}")).json()["stats"]["likes"]
    assert likes in (0, 1)


# ───────────────────────────── follows ─────────────────────────────

async def test_follow_toggle_counts_correctly(client, make_user):
    a, b = await make_user("student"), await make_user("student")
    r1 = await client.post(f"/api/users/{b['id']}/follow", headers=a["headers"])
    assert r1.status_code == 200 and r1.json() == {"status": "followed", "followers_count": 1}
    r2 = await client.post(f"/api/users/{b['id']}/follow", headers=a["headers"])
    assert r2.json() == {"status": "unfollowed", "followers_count": 0}
    assert (await client.post(f"/api/users/{a['id']}/follow", headers=a["headers"])).status_code == 400
    assert (await client.post("/api/users/9999/follow", headers=a["headers"])).status_code == 404


# ───────────────────────────── privacy ─────────────────────────────

async def test_public_endpoints_never_expose_email_or_account_metadata(client, make_user, post_problem):
    owner, student = await make_user("community"), await make_user("student")
    pid = await _problem(client, post_problem, owner)
    c = await client.post(f"/api/problems/{pid}/comments", json={"content": "Interesting problem, happy to help."}, headers=student["headers"])
    assert c.status_code == 201

    bodies = [
        (await client.get("/api/problems")).json(),
        (await client.get(f"/api/problems/{pid}")).json(),
        (await client.get(f"/api/problems/{pid}/comments")).json(),
        (await client.get(f"/api/users/{owner['id']}")).json(),
        (await client.get("/api/stats/sidebar")).json(),
        c.json(),
    ]
    forbidden_keys = {"email", "password_hash", "auth_provider", "is_email_verified", "google_provider_id", "last_active_at"}
    for body in bodies:
        flat = list(_walk(body))
        assert not (forbidden_keys & set(flat)), f"leaked key in {body!r}"
        assert not any("@example.com" in s for s in flat if isinstance(s, str)), "an e-mail address leaked"


async def test_users_own_account_still_includes_email(client, make_user):
    u = await make_user("student")
    me = (await client.get("/api/auth/me", headers=u["headers"])).json()
    assert me["email"] == u["email"] and me["role"] == "student"


async def test_direct_messages_work_and_do_not_leak_email(client, make_user):
    a, b = await make_user("student"), await make_user("community")
    conv = await client.post(f"/api/messages/conversations/with/{b['id']}", headers=a["headers"])
    assert conv.status_code == 200
    cid = conv.json()["id"]
    sent = await client.post(f"/api/messages/conversations/{cid}/messages", json={"content": "Hello!"}, headers=a["headers"])
    assert sent.status_code == 201
    listing = (await client.get("/api/messages/conversations", headers=b["headers"])).json()
    assert listing[0]["unread_count"] == 1
    assert not any("@" in s for s in _walk(listing) if isinstance(s, str))
    msgs = (await client.get(f"/api/messages/conversations/{cid}/messages", headers=b["headers"])).json()
    assert msgs[0]["content"] == "Hello!" and "email" not in msgs[0]["sender"]
    # a third party cannot read the conversation
    c = await make_user("student")
    assert (await client.get(f"/api/messages/conversations/{cid}/messages", headers=c["headers"])).status_code == 403
