from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.api.v1.endpoints.profile import get_or_create_profile
from app.db.session import get_db
from app.models.job import JobOffer
from app.models.user import User
from app.schemas.match import RecomputeMatchesResponse
from app.services.ai.factory import get_ai_provider
from app.services.matching.service import (
    ensure_profile_embedding,
    get_or_compute_job_match,
    prewarm_job_embeddings,
    profile_has_matching_input,
)

router = APIRouter(prefix="/matches", tags=["matches"])


@router.post(
    "/recompute",
    response_model=RecomputeMatchesResponse,
    summary="Recompute match scores for all active visible jobs",
)
async def recompute_matches(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecomputeMatchesResponse:
    profile = await get_or_create_profile(current_user, db)
    ai_provider = get_ai_provider()
    await ensure_profile_embedding(profile, current_user, ai_provider)

    if not profile_has_matching_input(profile):
        await db.commit()
        return RecomputeMatchesResponse(
            processed_jobs=0,
            cv_version_hash=profile.cv_version_hash or "",
            embedding_provider="none",
        )

    jobs_stmt = select(JobOffer).where(
        JobOffer.is_active.is_(True),
        or_(
            JobOffer.created_by_user_id.is_(None),
            JobOffer.created_by_user_id == current_user.id,
        ),
    )
    jobs = (await db.execute(jobs_stmt)).scalars().all()
    await prewarm_job_embeddings(jobs, ai_provider)

    for job in jobs:
        await get_or_compute_job_match(
            db=db,
            user=current_user,
            profile=profile,
            job=job,
            ai_provider=ai_provider,
            include_ai_gap=False,
            allow_reembed_job=False,
            allow_reembed_profile=False,
            auto_commit=False,
        )

    await db.commit()

    return RecomputeMatchesResponse(
        processed_jobs=len(jobs),
        cv_version_hash=profile.cv_version_hash or "",
        embedding_provider=ai_provider.provider_name,
    )
