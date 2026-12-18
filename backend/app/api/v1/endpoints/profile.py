from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.profile import ProfileRead, ProfileUpdate
from app.services.ai.factory import get_ai_provider
from app.services.matching.service import build_profile_version_hash, ensure_profile_embedding
from app.services.matching.skill_taxonomy import extract_skills_from_text, normalize_skill_list
from app.services.privacy.pdf_parser import extract_pdf_text_in_memory
from app.services.privacy.pii_scrubber import scrub_pii

router = APIRouter(prefix="/profile", tags=["profile"])


async def get_or_create_profile(user: User, db: AsyncSession) -> CandidateProfile:
    result = await db.execute(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
    return profile


@router.get("", response_model=ProfileRead, summary="Get authenticated user's candidate profile")
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProfileRead:
    profile = await get_or_create_profile(current_user, db)
    return ProfileRead.model_validate(profile)


@router.put("", response_model=ProfileRead, summary="Update candidate skills and preferences")
async def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProfileRead:
    profile = await get_or_create_profile(current_user, db)
    updates = payload.model_dump(exclude_unset=True)
    if "skills" in updates and updates["skills"] is not None:
        updates["skills"] = normalize_skill_list(updates["skills"])

    for field, value in updates.items():
        setattr(profile, field, value)

    profile.cv_version_hash = build_profile_version_hash(profile)
    profile.cv_embedding = None

    await db.commit()
    await db.refresh(profile)
    return ProfileRead.model_validate(profile)


@router.post(
    "/cv",
    response_model=ProfileRead,
    summary="Upload PDF CV in memory, scrub PII, extract skills, and embed profile",
)
async def upload_cv_pdf(
    file: UploadFile = File(...),
    replace_skills: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProfileRead:
    raw_bytes = await file.read()
    try:
        raw_text = extract_pdf_text_in_memory(raw_bytes, filename=file.filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    finally:
        # Explicitly drop reference to raw PDF bytes
        del raw_bytes
        await file.close()

    settings = get_settings()
    sanitized_text = (
        scrub_pii(raw_text, full_name=current_user.full_name)
        if settings.enable_pii_scrubber
        else raw_text
    )

    extracted_skills = extract_skills_from_text(sanitized_text)
    profile = await get_or_create_profile(current_user, db)
    if replace_skills:
        profile.skills = extracted_skills
    else:
        profile.skills = normalize_skill_list([*(profile.skills or []), *extracted_skills])

    profile.sanitized_cv_text = sanitized_text
    profile.structured_cv = {
        "extracted_skills": extracted_skills,
        "pii_scrubbed": settings.enable_pii_scrubber,
    }
    profile.cv_embedding = None

    ai_provider = get_ai_provider()
    await ensure_profile_embedding(profile, current_user, ai_provider)

    await db.commit()
    await db.refresh(profile)
    return ProfileRead.model_validate(profile)
