"""Authentication, authorization basics and the account pre-hijacking regression tests."""
import pytest
from sqlalchemy import select

from app.models import User
from app.services import auth_service

REG = {"email": "newuser@example.com", "password": "strongpassword123", "name": "New User", "poster_type": "individual"}


async def register(client, **overrides):
    body = dict(REG)
    body.update(overrides)
    return await client.post("/api/auth/register", json=body)


# ───────────────────────────── registration / login ─────────────────────────────

async def test_register_returns_token_and_user(client):
    r = await register(client)
    assert r.status_code == 200
    data = r.json()
    assert data["token_type"] == "bearer" and data["access_token"]
    assert data["user"]["email"] == "newuser@example.com"
    assert data["user"]["role"] == "community"            # default role
    assert data["user"]["is_email_verified"] is False      # no longer auto-verified


async def test_register_student_role_allowed(client):
    r = await register(client, email="s@example.com", role="student")
    assert r.status_code == 200 and r.json()["user"]["role"] == "student"


@pytest.mark.parametrize("role", ["admin", "expert", "superuser", ""])
async def test_register_cannot_choose_privileged_role(client, role):
    r = await register(client, email=f"x{role}@example.com", role=role)
    assert r.status_code == 422


async def test_register_validation(client):
    assert (await register(client, password="short")).status_code == 422
    assert (await register(client, email="not-an-email")).status_code == 422
    assert (await register(client, poster_type="alien")).status_code == 422


async def test_duplicate_registration(client):
    assert (await register(client)).status_code == 200
    r = await register(client)
    assert r.status_code == 400 and "already exists" in r.json()["detail"]
    # e-mail comparison is case-insensitive
    assert (await register(client, email="NEWUSER@example.com")).status_code == 400


async def test_login_and_me(client):
    await register(client)
    r = await client.post("/api/auth/login", json={"email": REG["email"], "password": REG["password"]})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == REG["email"]


async def test_login_wrong_password_and_unknown_user(client):
    await register(client)
    assert (await client.post("/api/auth/login", json={"email": REG["email"], "password": "wrongwrong1"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever123"})).status_code == 401


async def test_protected_endpoints_reject_missing_and_invalid_token(client):
    assert (await client.get("/api/auth/me")).status_code in (401, 403)
    r = await client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert r.status_code == 401 and "Could not validate credentials" in r.json()["detail"]


async def test_non_access_tokens_are_not_accepted_as_login(client):
    """A password-reset / e-mail-verification token is signed with the same key but must never authenticate."""
    await register(client)
    verify_token = auth_service.generate_email_verification_token(REG["email"])
    r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {verify_token}"})
    assert r.status_code == 401


# ───────────────────────────── role cannot be self-modified ─────────────────────────────

async def test_user_cannot_change_own_role_via_profile_update(client, make_user):
    u = await make_user("community")
    r = await client.put("/api/users/me", json={"name": "Renamed", "role": "admin"}, headers=u["headers"])
    assert r.status_code == 200
    assert r.json()["name"] == "Renamed"
    assert r.json()["role"] == "community"           # the extra field was ignored
    me = await client.get("/api/auth/me", headers=u["headers"])
    assert me.json()["role"] == "community"


async def test_user_cannot_change_email_or_verification_via_profile_update(client, make_user):
    u = await make_user("community", verified=False)
    await client.put("/api/users/me", json={"email": "attacker@example.com", "is_email_verified": True}, headers=u["headers"])
    me = (await client.get("/api/auth/me", headers=u["headers"])).json()
    assert me["email"] == u["email"] and me["is_email_verified"] is False


# ───────────────────────────── e-mail verification ─────────────────────────────

async def test_email_verification_flow(client):
    r = await register(client)
    assert r.json()["user"]["is_email_verified"] is False
    token = auth_service.generate_email_verification_token(REG["email"])
    v = await client.post("/api/auth/verify-email", json={"token": token})
    assert v.status_code == 200 and v.json()["user"]["is_email_verified"] is True


async def test_verify_email_rejects_wrong_token_types(client):
    await register(client)
    bad = auth_service.jwt.encode(
        {"sub": REG["email"], "type": "pending_registration", "exp": 9999999999},
        auth_service.settings.SECRET_KEY, algorithm="HS256",
    )
    assert (await client.post("/api/auth/verify-email", json={"token": bad})).status_code == 400
    assert (await client.post("/api/auth/verify-email", json={"token": "garbage"})).status_code == 400


# ───────────────────────────── Google sign-in & ACCOUNT PRE-HIJACKING ─────────────────────────────

def _google(monkeypatch, *, email, sub="g-123", verified=True, name="Google Person"):
    async def fake(token):
        return {"email": email, "name": name, "picture": "http://example.com/p.jpg", "sub": sub, "email_verified": verified}

    monkeypatch.setattr(auth_service, "verify_google_token", fake)


async def test_google_unverified_email_rejected(client, monkeypatch):
    _google(monkeypatch, email="g@example.com", verified=False)
    r = await client.post("/api/auth/google", json={"token": "t"})
    assert r.status_code == 400 and r.json()["detail"] == "Google account email is not verified"


async def test_google_new_user_is_verified(client, monkeypatch):
    _google(monkeypatch, email="fresh@example.com")
    r = await client.post("/api/auth/google", json={"token": "t"})
    assert r.status_code == 200
    u = r.json()["user"]
    assert u["auth_provider"] == "google" and u["is_email_verified"] is True and u["role"] == "community"


async def test_PREHIJACK_attacker_password_is_discarded_when_victim_signs_in_with_google(client, monkeypatch):
    """The vulnerability from the audit: attacker registers victim@… with a password they know; the real owner later
    uses Google. Before the fix the attacker could still log in to the account the victim now uses."""
    attacker = await register(client, email="victim@example.com", password="attackerpassword1", name="Attacker")
    assert attacker.status_code == 200 and attacker.json()["user"]["is_email_verified"] is False

    _google(monkeypatch, email="victim@example.com", sub="victim-google-sub", name="Real Victim")
    g = await client.post("/api/auth/google", json={"token": "t"})
    assert g.status_code == 200
    assert g.json()["user"]["is_email_verified"] is True
    assert g.json()["user"]["auth_provider"] == "google"

    # attacker's password no longer works
    r = await client.post("/api/auth/login", json={"email": "victim@example.com", "password": "attackerpassword1"})
    assert r.status_code == 401


async def test_google_links_to_verified_local_account_and_keeps_password(client, monkeypatch):
    await register(client, email="owner@example.com", password="ownerpassword1")
    tok = auth_service.generate_email_verification_token("owner@example.com")
    assert (await client.post("/api/auth/verify-email", json={"token": tok})).status_code == 200

    _google(monkeypatch, email="owner@example.com", sub="owner-sub")
    g = await client.post("/api/auth/google", json={"token": "t"})
    assert g.status_code == 200 and g.json()["user"]["auth_provider"] == "local_and_google"
    # the verified owner can still use their password
    assert (await client.post("/api/auth/login", json={"email": "owner@example.com", "password": "ownerpassword1"})).status_code == 200


async def test_google_rejects_a_second_different_google_identity(client, monkeypatch):
    _google(monkeypatch, email="one@example.com", sub="sub-A")
    assert (await client.post("/api/auth/google", json={"token": "t"})).status_code == 200
    _google(monkeypatch, email="one@example.com", sub="sub-B")
    assert (await client.post("/api/auth/google", json={"token": "t"})).status_code == 409


async def test_google_missing_email_is_a_400_not_a_crash(client, monkeypatch):
    _google(monkeypatch, email="")
    assert (await client.post("/api/auth/google", json={"token": "t"})).status_code == 400


# ───────────────────────────── password reset ─────────────────────────────

async def test_password_reset_is_single_use(client, SessionLocal):
    await register(client, email="reset@example.com", password="originalpassword1")
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.email == "reset@example.com"))).scalars().first()
        token = auth_service.generate_password_reset_token(user)

    ok = await client.post("/api/auth/reset-password", json={"token": token, "new_password": "brandnewpassword1"})
    assert ok.status_code == 200
    assert (await client.post("/api/auth/login", json={"email": "reset@example.com", "password": "brandnewpassword1"})).status_code == 200
    # the same link again must fail
    again = await client.post("/api/auth/reset-password", json={"token": token, "new_password": "anotherpassword1"})
    assert again.status_code == 400


async def test_password_reset_marks_email_verified(client, SessionLocal):
    await register(client, email="r2@example.com")
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.email == "r2@example.com"))).scalars().first()
        token = auth_service.generate_password_reset_token(user)
    await client.post("/api/auth/reset-password", json={"token": token, "new_password": "brandnewpassword1"})
    login = await client.post("/api/auth/login", json={"email": "r2@example.com", "password": "brandnewpassword1"})
    assert login.json()["user"]["is_email_verified"] is True


async def test_reset_rejects_wrong_token_type_and_weak_password(client, SessionLocal):
    await register(client, email="r3@example.com")
    vt = auth_service.generate_email_verification_token("r3@example.com")
    assert (await client.post("/api/auth/reset-password", json={"token": vt, "new_password": "brandnewpassword1"})).status_code == 400
    assert (await client.post("/api/auth/reset-password", json={"token": vt, "new_password": "short"})).status_code == 422


async def test_forgot_password_does_not_reveal_whether_email_exists(client):
    a = await client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    await register(client, email="exists@example.com")
    b = await client.post("/api/auth/forgot-password", json={"email": "exists@example.com"})
    assert a.status_code == b.status_code == 200 and a.json() == b.json()


# ───────────────────────────── optional: e-mail verification enforcement ─────────────────────────────

async def test_unverified_user_blocked_from_posting_when_verification_required(client, make_user, good_problem, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", True)
    u = await make_user("community", verified=False)
    r = await client.post("/api/problems", json=good_problem, headers=u["headers"])
    assert r.status_code == 403 and "verify" in r.json()["detail"].lower()
    v = await make_user("community", verified=True)
    assert (await client.post("/api/problems", json=good_problem, headers=v["headers"])).status_code == 201
