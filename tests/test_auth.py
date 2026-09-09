import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.main import app
from app.database import Base, get_db
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

# We use the real app and test client for basic auth endpoints.
# However, because the app uses async database connections, standard TestClient
# might hit the real database. To isolate, we will use an in-memory SQLite DB for tests.

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestingSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def override_get_db():
    async with TestingSessionLocal() as session:
        yield session

app.dependency_overrides[get_db] = override_get_db

@pytest_asyncio.fixture(autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest_asyncio.fixture
async def async_client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

@pytest.mark.asyncio
async def test_register_user(async_client):
    response = await async_client.post(
        "/api/auth/register",
        json={
            "email": "test@example.com",
            "password": "strongpassword123",
            "name": "Test User",
            "poster_type": "individual"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"
    assert "id" in data

@pytest.mark.asyncio
async def test_duplicate_registration(async_client):
    user_data = {
        "email": "test2@example.com",
        "password": "strongpassword123",
        "name": "Test User",
        "poster_type": "individual"
    }
    # First registration
    resp1 = await async_client.post("/api/auth/register", json=user_data)
    assert resp1.status_code == 200
    
    # Second registration with same email
    resp2 = await async_client.post("/api/auth/register", json=user_data)
    assert resp2.status_code == 400
    assert "already exists" in resp2.json()["detail"]

@pytest.mark.asyncio
async def test_login_user(async_client):
    # Register
    await async_client.post(
        "/api/auth/register",
        json={
            "email": "testlogin@example.com",
            "password": "strongpassword123",
            "name": "Test User",
            "poster_type": "individual"
        }
    )
    
    # Login
    response = await async_client.post(
        "/api/auth/login",
        json={
            "email": "testlogin@example.com",
            "password": "strongpassword123"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"

@pytest.mark.asyncio
async def test_get_me_with_valid_token(async_client):
    # Setup user and get token
    await async_client.post(
        "/api/auth/register",
        json={
            "email": "testme@example.com",
            "password": "password123",
            "name": "Me User",
            "poster_type": "individual"
        }
    )
    login_resp = await async_client.post(
        "/api/auth/login",
        json={"email": "testme@example.com", "password": "password123"}
    )
    token = login_resp.json()["access_token"]
    
    # Fetch /me
    response = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert response.json()["email"] == "testme@example.com"

@pytest.mark.asyncio
async def test_protected_endpoints_reject_invalid_token(async_client):
    # Request without token
    response1 = await async_client.get("/api/auth/me")
    assert response1.status_code == 403 or response1.status_code == 401
    
    # Request with invalid token
    response2 = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.token.here"}
    )
    assert response2.status_code == 401
    assert "Could not validate credentials" in response2.json()["detail"]

@pytest.mark.asyncio
async def test_google_auth_email_not_verified_rejects(async_client, monkeypatch):
    # We will mock verify_google_token to return a payload with email_verified=False
    from app.services import auth_service
    async def mock_verify_google_token(token):
        return {
            "email": "google_test@example.com",
            "name": "Google User",
            "picture": "http://example.com/pic.jpg",
            "sub": "1234567890",
            "email_verified": False
        }
    
    monkeypatch.setattr(auth_service, "verify_google_token", mock_verify_google_token)
    
    response = await async_client.post(
        "/api/auth/google",
        json={"token": "mock_unverified_token"}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Google account email is not verified"

@pytest.mark.asyncio
async def test_google_auth_success_and_linking(async_client, monkeypatch):
    # Create existing local user
    await async_client.post(
        "/api/auth/register",
        json={
            "email": "linkme@example.com",
            "password": "password123",
            "name": "Link User",
            "poster_type": "individual"
        }
    )
    
    # Mock verify_google_token to return verified payload for same email
    from app.services import auth_service
    async def mock_verify_google_token(token):
        return {
            "email": "linkme@example.com",
            "name": "Link User (Google)",
            "picture": "http://example.com/pic.jpg",
            "sub": "9876543210",
            "email_verified": True
        }
    
    monkeypatch.setattr(auth_service, "verify_google_token", mock_verify_google_token)
    
    # Trigger Google login
    response = await async_client.post(
        "/api/auth/google",
        json={"token": "mock_valid_token"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user"]["email"] == "linkme@example.com"
    assert data["user"]["auth_provider"] == "local_and_google"
