import httpx
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from fastapi.concurrency import run_in_threadpool
from .config import settings
from fastapi import HTTPException, status
import structlog

logger = structlog.get_logger()

GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"

async def get_google_provider_cfg():
    async with httpx.AsyncClient() as client:
        response = await client.get(GOOGLE_DISCOVERY_URL)
        if response.status_code == 200:
            return response.json()
        else:
            logger.error("google_discovery_failed", status=response.status_code)
            raise HTTPException(status_code=500, detail="Failed to fetch Google provider config")

async def verify_google_token(token: str) -> dict:
    """Verifies the Google OAuth ID token using the official google-auth library."""
    try:
        # Run the synchronous verify_oauth2_token in a threadpool
        # It handles fetching/caching JWKS and signature verification
        request = google_requests.Request()
        token_info = await run_in_threadpool(
            id_token.verify_oauth2_token,
            token,
            request,
            settings.GOOGLE_CLIENT_ID
        )
        return token_info
    except ValueError as e:
        # Invalid token
        logger.error("google_token_verification_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google Authentication Token",
        )

