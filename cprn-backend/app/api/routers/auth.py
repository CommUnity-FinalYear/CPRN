from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.schemas.user import UserCreate, UserResponse
from app.schemas.auth import (
    Token, LoginRequest, GoogleLoginRequest, EmailVerificationRequest, ForgotPasswordRequest, ResetPasswordRequest,
)
from app.services import auth_service
from app.core.security import create_access_token
from app.core.rate_limit import rate_limit
from app.dependencies.auth import get_current_active_user
from app.models import User
from app.core.email import send_verification_email, send_password_reset_email
from app.core.config import settings
import structlog

logger = structlog.get_logger()

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=Token, dependencies=[Depends(rate_limit("auth-register", 10, 3600))])
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    """Creates the account and returns a JWT so the user is logged in immediately.

    The e-mail address starts *unverified*; a verification link is sent. Role is limited to community/student –
    experts and administrators are granted by an administrator."""
    user = await auth_service.create_user_direct(db, user_in)
    token = auth_service.generate_email_verification_token(user.email)
    sent = await send_verification_email(user.email, f"{settings.FRONTEND_URL}/auth/verify-email?token={token}")
    if not sent:
        logger.warning("verification_email_not_sent", user_id=user.id)   # never log the link itself
    access_token = create_access_token(subject=str(user.id))
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.post("/login", response_model=Token, dependencies=[Depends(rate_limit("auth-login", 15, 60))])
async def login(login_data: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await auth_service.authenticate_user(db, login_data.email, login_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(subject=str(user.id))
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.post("/swagger-token", include_in_schema=False, dependencies=[Depends(rate_limit("auth-login", 15, 60))])
async def swagger_login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    # This endpoint is specifically for Swagger UI's "Authorize" button
    user = await auth_service.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(subject=str(user.id))
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/google", response_model=Token, dependencies=[Depends(rate_limit("auth-google", 20, 60))])
async def google_login(google_data: GoogleLoginRequest, db: AsyncSession = Depends(get_db)):
    user, access_token = await auth_service.authenticate_google_user(db, google_data.token)
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.post("/verify-email", response_model=Token, dependencies=[Depends(rate_limit("auth-verify", 20, 3600))])
async def verify_email(data: EmailVerificationRequest, db: AsyncSession = Depends(get_db)):
    """Verifies the e-mail address from the link that was e-mailed and returns a JWT (auto-login)."""
    user = await auth_service.verify_email(db, data.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    access_token = create_access_token(subject=str(user.id))
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.post("/resend-verification", dependencies=[Depends(rate_limit("auth-resend", 5, 3600))])
async def resend_verification(current_user: User = Depends(get_current_active_user)):
    if current_user.is_email_verified:
        return {"message": "Your e-mail address is already verified."}
    token = auth_service.generate_email_verification_token(current_user.email)
    sent = await send_verification_email(current_user.email, f"{settings.FRONTEND_URL}/auth/verify-email?token={token}")
    if not sent:
        logger.warning("verification_email_not_sent", user_id=current_user.id)
    return {"message": "If e-mail delivery is configured, a new verification link has been sent."}


@router.post("/forgot-password", dependencies=[Depends(rate_limit("auth-forgot", 5, 3600))])
async def forgot_password(data: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    user = await auth_service.get_user_by_email(db, data.email)
    if user:
        token = auth_service.generate_password_reset_token(user)
        reset_link = f"{settings.FRONTEND_URL}/auth/reset-password?token={token}"
        sent = await send_password_reset_email(user.email, reset_link)
        if not sent:
            # The link is a bearer credential: it must never be written to logs.
            logger.warning("password_reset_email_not_sent", user_id=user.id)
    # Always return 200 to avoid leaking which emails are registered
    return {"message": "If that email is registered, you will receive a password reset link."}


@router.post("/reset-password", dependencies=[Depends(rate_limit("auth-reset", 10, 3600))])
async def reset_password(data: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    success = await auth_service.reset_password(db, data.token, data.new_password)
    if not success:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token")
    return {"message": "Password successfully reset"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_active_user)):
    return current_user
