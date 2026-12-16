import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import structlog
import os

from app import database
from app.core.config import settings
from app.api.routers import auth, problems, messages, uploads, users, dm, stats, teams, proposals, admin, moderation, feedback

# Configure structlog
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.dict_tracebacks,
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure upload directory exists
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    if settings.ENVIRONMENT == "production" and settings.ENABLE_TEST_LOGIN_PAGE:
        logger.warning("ENABLE_TEST_LOGIN_PAGE is on in production – turn it off")
    logger.info("startup_completed")
    yield
    logger.info("shutting_down")

app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

# CORS configuration
origins = [
    settings.FRONTEND_URL,
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_INLINE_OK_PREFIXES = (".png", ".jpg", ".jpeg", ".gif", ".pdf")


@app.middleware("http")
async def harden_uploads(request: Request, call_next):
    """Uploaded files are user content: forbid MIME sniffing and force Office files to download."""
    response = await call_next(request)
    if request.url.path.startswith("/uploads/"):
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not request.url.path.lower().endswith(_INLINE_OK_PREFIXES):
            response.headers["Content-Disposition"] = "attachment"
    return response


# Mount static files for local uploads
if settings.STORAGE_TYPE == "local":
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Include routers
for _router in (auth, problems, messages, uploads, users, dm, stats, teams, proposals, admin, moderation, feedback):
    app.include_router(_router.router, prefix=settings.API_V1_STR)


@app.get("/")
async def read_root():
    return {"message": "CommUnity API is running"}


if settings.ENABLE_TEST_LOGIN_PAGE:
    @app.get("/test-login", response_class=HTMLResponse)
    async def test_login_page():
        """Developer helper (off by default; enable with ENABLE_TEST_LOGIN_PAGE=true, never in production)."""
        html_content = f"""
        <!DOCTYPE html>
        <html>
          <head>
            <title>Test Google Login</title>
            <script src="https://accounts.google.com/gsi/client" async defer></script>
          </head>
          <body style="font-family: sans-serif; padding: 2rem;">
            <h2>Test Google Authentication</h2>
            <div id="g_id_onload" data-client_id="{settings.GOOGLE_CLIENT_ID}" data-context="signin"
                 data-ux_mode="popup" data-callback="handleCredentialResponse" data-auto_prompt="false"></div>
            <div class="g_id_signin" data-type="standard" data-shape="rectangular" data-theme="outline"
                 data-text="signin_with" data-size="large" data-logo_alignment="left"></div>
            <pre id="response" style="background:#f4f4f4;padding:1rem;border-radius:5px;white-space:pre-wrap;"></pre>
            <script>
              function handleCredentialResponse(response) {{
                 fetch('/api/auth/google', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }},
                     body: JSON.stringify({{ token: response.credential }}) }})
                 .then(res => res.json())
                 .then(data => {{ document.getElementById('response').textContent = JSON.stringify(data, null, 2); }})
                 .catch(err => {{ document.getElementById('response').textContent = "Error: " + err; }});
              }}
            </script>
          </body>
        </html>
        """
        return HTMLResponse(content=html_content, status_code=200)


@app.get("/health")
async def health_check(db: AsyncSession = Depends(database.get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "healthy"}
    except Exception as e:
        # details go to the log only – never to the caller
        logger.error("health_check_failed", error=str(e))
        return JSONResponse(status_code=503, content={"status": "unhealthy"})
