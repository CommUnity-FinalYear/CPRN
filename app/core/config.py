from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "CommUnity API"
    API_V1_STR: str = "/api"
    ENVIRONMENT: str = "development"  # development | test | production

    # DB Settings
    DATABASE_URL: str

    # Auth/Security Settings
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # When true, posting problems/proposals/comments requires a verified e-mail address.
    # Strongly recommended for any pilot (needs RESEND_API_KEY so users can receive the link).
    REQUIRE_EMAIL_VERIFICATION: bool = False

    # CORS
    FRONTEND_URL: str = "http://localhost:3000"

    # Google OAuth
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: Optional[str] = None

    # Email — Resend (https://resend.com)
    RESEND_API_KEY: Optional[str] = None          # Get free API key at resend.com
    EMAILS_FROM_NAME: str = "CommUnity"
    EMAILS_FROM_EMAIL: str = "onboarding@resend.dev"  # Use your verified domain in prod

    # Storage
    STORAGE_TYPE: str = "local"
    UPLOAD_DIR: str = "uploads"
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024

    # Content moderation (automated abuse detection)
    MODERATION_ENABLED: bool = True
    # Submissions whose risk score is >= this value are held for administrator review.
    # Default = the threshold selected on the DEV set and frozen for the reported test evaluation
    # (experiments/abuse_detection_report.md). Change it deliberately: other values were not evaluated.
    MODERATION_FLAG_THRESHOLD: float = 0.40

    # Expert review: weights of the four evaluation criteria (feasibility, technical quality, impact,
    # implementation strategy). They are normalised, so only the ratios matter.
    REVIEW_WEIGHT_FEASIBILITY: float = 1.0
    REVIEW_WEIGHT_TECHNICAL: float = 1.0
    REVIEW_WEIGHT_IMPACT: float = 1.0
    REVIEW_WEIGHT_IMPLEMENTATION: float = 1.0

    # Rate limiting (in-memory, per process – see app/core/rate_limit.py)
    RATE_LIMIT_ENABLED: bool = True

    # Debug helper page /test-login (Google sign-in test). Never enable in production.
    ENABLE_TEST_LOGIN_PAGE: bool = False

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")


settings = Settings()
