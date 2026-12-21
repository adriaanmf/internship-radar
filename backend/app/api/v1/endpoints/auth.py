import logging
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_verification_code,
    hash_password,
    hash_verification_code,
    verify_password,
    verify_verification_code,
)
from app.db.seed_demo import ensure_demo_seed
from app.db.session import get_db
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    TokenPair,
    UserRead,
    VerifyEmailRequest,
)
from app.services.email_service import send_verification_email

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)
_MAX_VERIFICATION_ATTEMPTS = 5


def _build_token_pair(user: User) -> TokenPair:
    subject = str(user.id)
    return TokenPair(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


async def _assign_and_send_code(user: User, language: str) -> None:
    settings = get_settings()
    code = generate_verification_code()
    user.verification_code_hash = hash_verification_code(user.email, code)
    user.verification_expires_at = datetime.now(UTC) + timedelta(
        minutes=settings.verification_code_expire_minutes
    )
    user.verification_attempts = 0
    await send_verification_email(
        to_email=user.email,
        full_name=user.full_name,
        code=code,
        language=language,
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    require_verification = settings.email_verification_enabled
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_demo=False,
        is_email_verified=not require_verification,
    )
    db.add(user)
    await db.flush()

    profile = CandidateProfile(user_id=user.id)
    db.add(profile)

    if require_verification:
        try:
            await _assign_and_send_code(user, payload.language)
        except Exception as exc:
            await db.rollback()
            status_hint = (
                f" HTTP {exc.response.status_code}"
                if isinstance(exc, httpx.HTTPStatusError)
                else ""
            )
            logger.warning(
                "Verification email delivery failed (%s%s).",
                type(exc).__name__,
                status_hint,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not deliver verification email. Please try again later.",
            ) from exc

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc
    await db.refresh(user)

    if require_verification:
        return RegisterResponse(
            user=UserRead.model_validate(user),
            verification_required=True,
        )

    tokens = _build_token_pair(user)
    return RegisterResponse(
        user=UserRead.model_validate(user),
        verification_required=False,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.post(
    "/verify-email",
    response_model=AuthResponse,
    summary="Verify email using the 6-digit OTP code and sign in",
)
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    user = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email or verification code",
        )
    if user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already verified",
        )
    if user.verification_attempts >= _MAX_VERIFICATION_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please request a new verification code.",
        )
    if user.verification_expires_at is None or user.verification_expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired. Please request a new code.",
        )
    if not verify_verification_code(normalized_email, payload.code, user.verification_code_hash):
        user.verification_attempts += 1
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code",
        )

    user.is_email_verified = True
    user.verification_code_hash = None
    user.verification_expires_at = None
    user.verification_attempts = 0
    await db.commit()
    await db.refresh(user)

    tokens = _build_token_pair(user)
    return AuthResponse(
        user=UserRead.model_validate(user),
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    summary="Resend a 6-digit verification code to an unverified email",
)
async def resend_verification(
    payload: ResendVerificationRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if settings.email_verification_enabled and user is not None and not user.is_email_verified:
        try:
            await _assign_and_send_code(user, payload.language)
            await db.commit()
        except Exception as exc:
            await db.rollback()
            status_hint = (
                f" HTTP {exc.response.status_code}"
                if isinstance(exc, httpx.HTTPStatusError)
                else ""
            )
            logger.warning(
                "Verification email resend failed (%s%s).",
                type(exc).__name__,
                status_hint,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not deliver verification email. Please try again later.",
            ) from exc

    return MessageResponse(
        message="If that account exists and awaits verification, a new 6-digit code has been sent."
    )


@router.post("/login", response_model=AuthResponse, summary="Authenticate with email and password")
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if settings.email_verification_enabled and not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required",
        )

    tokens = _build_token_pair(user)
    return AuthResponse(
        user=UserRead.model_validate(user),
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.post("/refresh", response_model=TokenPair, summary="Rotate access and refresh tokens")
async def refresh_tokens(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    try:
        claims = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = uuid.UUID(str(claims["sub"]))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    settings = get_settings()
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found for refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if settings.email_verification_enabled and not user.is_email_verified and not user.is_demo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required",
        )

    return _build_token_pair(user)


@router.post("/demo", response_model=AuthResponse, summary="Sign in as the public demo candidate")
async def demo_login(db: AsyncSession = Depends(get_db)) -> AuthResponse:
    settings = get_settings()
    if not settings.demo_user_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo mode is disabled",
        )

    user = await ensure_demo_seed(db)
    tokens = _build_token_pair(user)
    return AuthResponse(
        user=UserRead.model_validate(user),
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.get("/me", response_model=UserRead, summary="Get current authenticated user")
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
