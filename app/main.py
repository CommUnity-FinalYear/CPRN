import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import structlog
import os

from app import database
from app.core.config import settings
from app.api.routers import auth, problems, messages, uploads, users, dm, stats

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

# Mount static files for local uploads
if settings.STORAGE_TYPE == "local":
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Include routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(problems.router, prefix=settings.API_V1_STR)
app.include_router(messages.router, prefix=settings.API_V1_STR)
app.include_router(uploads.router, prefix=settings.API_V1_STR)
app.include_router(users.router, prefix=settings.API_V1_STR)
app.include_router(dm.router, prefix=settings.API_V1_STR)
app.include_router(stats.router, prefix=settings.API_V1_STR)


@app.get("/")
async def read_root():
    return {"message": "CommUnity API is running"}

@app.get("/test-login", response_class=HTMLResponse)
async def test_login_page():
    html_content = f"""
    <!DOCTYPE html>
    <html>
      <head>
        <title>Test Google Login</title>
        <script src="https://accounts.google.com/gsi/client" async defer></script>
      </head>
      <body style="font-family: sans-serif; padding: 2rem;">
        <h2>Test Google Authentication</h2>
        <p>This page simulates the frontend login flow.</p>
        
        <div id="g_id_onload"
             data-client_id="{settings.GOOGLE_CLIENT_ID}"
             data-context="signin"
             data-ux_mode="popup"
             data-callback="handleCredentialResponse"
             data-auto_prompt="false">
        </div>

        <div class="g_id_signin"
             data-type="standard"
             data-shape="rectangular"
             data-theme="outline"
             data-text="signin_with"
             data-size="large"
             data-logo_alignment="left">
        </div>
        
        <div style="margin-top: 2rem;">
            <h3>Backend Response:</h3>
            <pre id="response" style="background: #f4f4f4; padding: 1rem; border-radius: 5px; white-space: pre-wrap;"></pre>
        </div>

        <script>
          function handleCredentialResponse(response) {{
             console.log("Encoded JWT ID token: " + response.credential);
             
             fetch('/api/auth/google', {{
                 method: 'POST',
                 headers: {{
                     'Content-Type': 'application/json'
                 }},
                 body: JSON.stringify({{ token: response.credential }})
             }})
             .then(res => res.json())
             .then(data => {{
                 document.getElementById('response').textContent = JSON.stringify(data, null, 2);
             }})
             .catch(err => {{
                 document.getElementById('response').textContent = "Error: " + err;
             }});
          }}
        </script>
      </body>
    </html>
    """
    return HTMLResponse(content=html_content, status_code=200)

@app.get("/health")
async def health_check(db: AsyncSession = Depends(database.get_db)):
    try:
        # Simple query to check database connection
        await db.execute(text("SELECT 1"))
        return {"status": "healthy"}
    except Exception as e:
        logger.error("health_check_failed", error=str(e))
        return {"status": "unhealthy", "error": str(e)}
