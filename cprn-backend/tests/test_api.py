import pytest


async def test_read_root(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert r.json() == {"message": "CommUnity API is running"}


async def test_health_check(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "healthy"}


async def test_debug_login_page_is_not_exposed_by_default(client):
    assert (await client.get("/test-login")).status_code == 404


async def test_openapi_lists_new_endpoints(client):
    paths = (await client.get("/openapi.json")).json()["paths"]
    for p in ("/api/proposals", "/api/teams", "/api/admin/moderation", "/api/problems", "/api/feedback"):
        assert p in paths


async def test_legacy_proposal_thread_endpoints_are_retired(client, make_user):
    """The old thread API wrote unmoderated content; it must not be usable any more."""
    u = await make_user("student")
    r = await client.post("/api/messages/proposals", json={"problem_id": 1, "content": "x"}, headers=u["headers"])
    assert r.status_code == 410
    r = await client.post("/api/messages/threads/1/messages", json={"content": "x"}, headers=u["headers"])
    assert r.status_code == 410
