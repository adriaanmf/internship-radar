import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.hashing import compute_job_dedup_hash
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.job import JobOffer
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])

DEMO_USER_EMAIL = "demo@internship-radar.dev"


def _build_token_pair(user: User) -> TokenPair:
    subject = str(user.id)
    return TokenPair(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_demo=False,
    )
    db.add(user)
    await db.flush()

    profile = CandidateProfile(user_id=user.id)
    db.add(profile)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc
    await db.refresh(user)

    tokens = _build_token_pair(user)
    return AuthResponse(
        user=UserRead.model_validate(user),
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.post("/login", response_model=AuthResponse, summary="Authenticate with email and password")
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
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

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found for refresh token",
            headers={"WWW-Authenticate": "Bearer"},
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

    result = await db.execute(select(User).where(User.email == DEMO_USER_EMAIL))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(str(uuid.uuid4())),
            full_name="Alex Mercer (Demo)",
            is_demo=True,
        )
        db.add(user)
        await db.flush()

        profile = CandidateProfile(
            user_id=user.id,
            skills=["Python", "FastAPI", "PostgreSQL", "React", "TypeScript", "Docker", "Git"],
            target_roles=[
                "Backend Engineer Intern",
                "Full Stack Intern",
                "Junior Python Developer",
            ],
            target_regions=["EU", "REMOTE"],
            work_authorizations=["EU"],
            spoken_languages=["English", "Spanish"],
            preferred_modalities=["remote", "hybrid"],
            experience_level="intern",
            sanitized_cv_text=(
                "[CANDIDATE] — Computer Science undergraduate seeking 2027 SWE Internship. "
                "Projects: REST APIs with FastAPI & PostgreSQL, React/TS dashboards, Docker."
            ),
        )
        db.add(profile)
        await db.commit()
        await db.refresh(user)

    public_jobs_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(JobOffer)
                .where(JobOffer.created_by_user_id.is_(None))
            )
        ).scalar_one()
    )
    if public_jobs_count == 0:
        now = datetime.now(UTC)
        demo_jobs = [
            {
                "source": "arbeitnow",
                "external_id": "demo-eu-1",
                "url": "https://example.eu/jobs/backend-intern-berlin",
                "title": "Backend Engineering Intern (Python / FastAPI)",
                "company": "NordicFlow GmbH",
                "location": "Berlin, Germany",
                "region": "EU",
                "country_code": "DE",
                "modality": "hybrid",
                "seniority": "intern",
                "languages_required": ["English"],
                "requires_local_work_auth": False,
                "description_raw": (
                    "Required: Python, FastAPI, PostgreSQL, Docker, Git, REST APIs.\n"
                    "Nice to have: Kubernetes, CI/CD, Pytest."
                ),
                "deadline_at": now + timedelta(days=5),
            },
            {
                "source": "remotive",
                "external_id": "demo-eu-2",
                "url": "https://example.eu/jobs/fullstack-intern-madrid",
                "title": "Full Stack Software Intern (React + Python)",
                "company": "IberiaCloud",
                "location": "Madrid, Spain (Remote EU)",
                "region": "EU",
                "country_code": "ES",
                "modality": "remote",
                "seniority": "intern",
                "languages_required": ["English", "Spanish"],
                "requires_local_work_auth": False,
                "description_raw": (
                    "Required: React, TypeScript, Python, PostgreSQL, Git.\n"
                    "Nice to have: Tailwind CSS, Docker, Vitest."
                ),
                "deadline_at": now + timedelta(days=12),
            },
            {
                "source": "greenhouse:maplecloud",
                "external_id": "demo-na-1",
                "url": "https://example.ca/jobs/swe-coop-toronto",
                "title": "Software Engineer Co-op (Cloud Platform)",
                "company": "MapleCloud Systems",
                "location": "Toronto, Ontario, Canada",
                "region": "NA",
                "country_code": "CA",
                "modality": "hybrid",
                "seniority": "coop",
                "languages_required": ["English"],
                "requires_local_work_auth": True,
                "description_raw": (
                    "Required: Python, Go, Docker, Kubernetes, AWS, Linux.\n"
                    "Nice to have: PostgreSQL, CI/CD.\n"
                    "Must be authorized to work in Canada."
                ),
                "deadline_at": now + timedelta(days=3),
            },
            {
                "source": "lever:axonlabs",
                "external_id": "demo-na-2",
                "url": "https://example.us/jobs/junior-ai-engineer",
                "title": "Junior Applied AI Engineer",
                "company": "AxonLabs US",
                "location": "San Francisco, USA (Remote)",
                "region": "NA",
                "country_code": "US",
                "modality": "remote",
                "seniority": "junior",
                "languages_required": ["English"],
                "requires_local_work_auth": True,
                "description_raw": (
                    "Required: Python, FastAPI, PyTorch, PostgreSQL, Docker.\n"
                    "Nice to have: React, TypeScript.\n"
                    "No visa sponsorship available."
                ),
                "deadline_at": now + timedelta(days=18),
            },
        ]
        for item in demo_jobs:
            dedup = compute_job_dedup_hash(
                source=str(item["source"]),
                title=str(item["title"]),
                company=str(item["company"]),
                url=str(item["url"]),
                external_id=str(item["external_id"]),
                owner_user_id=None,
            )
            db.add(
                JobOffer(
                    created_by_user_id=None,
                    dedup_hash=dedup,
                    published_at=now,
                    **item,
                )
            )
        await db.commit()

    tokens = _build_token_pair(user)
    return AuthResponse(
        user=UserRead.model_validate(user),
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )


@router.get("/me", response_model=UserRead, summary="Get current authenticated user")
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
