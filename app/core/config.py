from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "CommUnity API"
    API_V1_STR: str = "/api"
    
    # DB Settings
    DATABASE_URL: str
    
    # Auth/Security Settings
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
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
    
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

settings = Settings()
