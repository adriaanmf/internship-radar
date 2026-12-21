import json
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.job import JobOffer
from app.models.match import JobMatch
from app.models.profile import CandidateProfile
from app.models.user import User
from app.schemas.match import JobMatchSummaryRead
from app.services.ai.base import AIProvider, GapAnalysisOutput
from app.services.matching.scorer import compute_cv_version_hash, compute_hybrid_score
from app.services.matching.skill_taxonomy import (
    extract_job_requirements_heuristic,
    normalize_skill_list,
)
from app.services.privacy.pii_scrubber import build_anonymous_ai_profile_summary


def _resolve_effective_provider(ai_provider: AIProvider, *, fallback_attr: str) -> str:
    """Return 'mock' when a remote/local provider fell back so stale mock data isn't mislabeled."""
    if getattr(ai_provider, fallback_attr, False):
        return "mock"
    return ai_provider.provider_name


def parse_gap_analysis(raw_summary: str | None) -> GapAnalysisOutput | None:
    if not raw_summary:
        return None
    try:
        return GapAnalysisOutput.model_validate_json(raw_summary)
    except Exception:
        return GapAnalysisOutput(summary=raw_summary)


def profile_has_matching_input(profile: CandidateProfile) -> bool:
    """Return True only when the candidate has provided skills or a CV summary."""
    has_skills = bool(normalize_skill_list(profile.skills or []))
    has_cv = bool((profile.sanitized_cv_text or "").strip())
    return has_skills or has_cv


def build_profile_version_hash(profile: CandidateProfile) -> str:
    return compute_cv_version_hash(
        skills=profile.skills or [],
        experience_level=profile.experience_level or "intern",
        target_regions=profile.target_regions or [],
        work_authorizations=profile.work_authorizations or [],
        spoken_languages=profile.spoken_languages or [],
        sanitized_cv_text=profile.sanitized_cv_text,
    )


async def ensure_profile_embedding(
    profile: CandidateProfile,
    user: User,
    ai_provider: AIProvider,
    *,
    allow_reembed: bool = True,
) -> bool:
    """Ensure cv_version_hash and 768d cv_embedding are up to date; return True if modified."""
    version_hash = build_profile_version_hash(profile)
    if not profile_has_matching_input(profile):
        changed = (
            profile.cv_embedding is not None
            or profile.cv_version_hash != version_hash
            or profile.embedding_provider is not None
        )
        profile.cv_embedding = None
        profile.cv_version_hash = version_hash
        profile.embedding_provider = None
        return changed

    needs_embed = profile.cv_embedding is None or (
        allow_reembed
        and (
            profile.cv_version_hash != version_hash
            or profile.embedding_provider != ai_provider.provider_name
        )
    )
    if not needs_embed:
        return False

    settings = get_settings()
    anon = build_anonymous_ai_profile_summary(
        skills=profile.skills or [],
        experience_level=profile.experience_level or "intern",
        target_roles=profile.target_roles or [],
        target_regions=profile.target_regions or [],
        spoken_languages=profile.spoken_languages or [],
        sanitized_cv_text=profile.sanitized_cv_text,
        full_name=user.full_name,
        enable_scrubber=settings.enable_pii_scrubber,
    )
    embed_input = (
        f"Level: {anon['experience_level']}. "
        f"Roles: {', '.join(anon['target_roles'])}. "
        f"Skills: {', '.join(anon['skills'])}. "
        f"Summary: {anon['technical_summary']}"
    )
    profile.cv_embedding = await ai_provider.embed_text(embed_input)
    profile.cv_version_hash = version_hash
    profile.embedding_provider = _resolve_effective_provider(
        ai_provider, fallback_attr="last_embed_used_fallback"
    )
    return True


async def ensure_job_analyzed(
    job: JobOffer,
    ai_provider: AIProvider,
    *,
    force_reembed: bool = False,
    allow_reembed: bool = True,
) -> bool:
    """Ensure job parsed_requirements and 768d job_embedding exist; return True if modified."""
    changed = False
    if not job.parsed_requirements:
        required, nice = extract_job_requirements_heuristic(job.title, job.description_raw)
        job.parsed_requirements = {
            "required_skills": required,
            "nice_to_have_skills": nice,
        }
        changed = True

    needs_embed = job.job_embedding is None or (
        allow_reembed and (job.embedding_provider != ai_provider.provider_name or force_reembed)
    )
    if needs_embed:
        embed_input = f"{job.title}\n{job.company}\n{job.location}\n{job.description_raw[:1500]}"
        job.job_embedding = await ai_provider.embed_text(embed_input)
        job.embedding_provider = _resolve_effective_provider(
            ai_provider, fallback_attr="last_embed_used_fallback"
        )
        changed = True

    return changed


async def prewarm_job_embeddings(
    jobs: Sequence[JobOffer],
    ai_provider: AIProvider,
    *,
    force_reembed: bool = False,
    max_jobs: int | None = None,
) -> bool:
    """Batch-embed unanalyzed or provider-stale jobs in chunked API round-trips."""
    changed = False
    to_embed: list[JobOffer] = []
    inputs: list[str] = []

    for job in jobs:
        if not job.parsed_requirements:
            required, nice = extract_job_requirements_heuristic(job.title, job.description_raw)
            job.parsed_requirements = {
                "required_skills": required,
                "nice_to_have_skills": nice,
            }
            changed = True
        needs_embed = (
            job.job_embedding is None
            or job.embedding_provider != ai_provider.provider_name
            or force_reembed
        )
        if needs_embed and (max_jobs is None or len(to_embed) < max_jobs):
            to_embed.append(job)
            inputs.append(
                f"{job.title}\n{job.company}\n{job.location}\n{job.description_raw[:1500]}"
            )

    if not to_embed:
        return changed

    embed_batch = getattr(ai_provider, "embed_batch", None)
    for start in range(0, len(to_embed), 20):
        chunk_jobs = to_embed[start : start + 20]
        chunk_inputs = inputs[start : start + 20]
        if callable(embed_batch):
            vectors = await embed_batch(chunk_inputs)
        else:
            vectors = [await ai_provider.embed_text(text) for text in chunk_inputs]

        provider_label = _resolve_effective_provider(
            ai_provider, fallback_attr="last_embed_used_fallback"
        )
        for job, vec in zip(chunk_jobs, vectors, strict=True):
            job.job_embedding = vec
            job.embedding_provider = provider_label
        changed = True
        if provider_label != ai_provider.provider_name:
            break

    return changed


async def get_or_compute_job_match(
    *,
    db: AsyncSession,
    user: User,
    profile: CandidateProfile,
    job: JobOffer,
    ai_provider: AIProvider,
    include_ai_gap: bool = False,
    language: str = "en",
    force_refresh_ai: bool = False,
    force_reembed_job: bool = False,
    allow_reembed_job: bool = True,
    allow_reembed_profile: bool = True,
    auto_commit: bool = True,
) -> JobMatchSummaryRead:
    profile_changed = await ensure_profile_embedding(
        profile,
        user,
        ai_provider,
        allow_reembed=allow_reembed_profile,
    )
    job_changed = await ensure_job_analyzed(
        job,
        ai_provider,
        force_reembed=force_reembed_job,
        allow_reembed=allow_reembed_job,
    )
    version_hash = profile.cv_version_hash or build_profile_version_hash(profile)

    existing_stmt = select(JobMatch).where(
        JobMatch.user_id == user.id,
        JobMatch.job_id == job.id,
        JobMatch.cv_version_hash == version_hash,
    )
    cached = (await db.execute(existing_stmt)).scalar_one_or_none()

    parsed_req = job.parsed_requirements or {}
    required_skills = list(parsed_req.get("required_skills", []))
    nice_skills = list(parsed_req.get("nice_to_have_skills", []))

    cv_vec = list(profile.cv_embedding) if profile.cv_embedding is not None else None
    job_vec = list(job.job_embedding) if job.job_embedding is not None else None

    breakdown = compute_hybrid_score(
        candidate_skills=profile.skills or [],
        candidate_level=profile.experience_level or "intern",
        candidate_regions=profile.target_regions or [],
        candidate_work_auth=profile.work_authorizations or [],
        candidate_languages=profile.spoken_languages or [],
        required_skills=required_skills,
        nice_to_have_skills=nice_skills,
        job_seniority=job.seniority,
        job_region=job.region,
        job_languages=job.languages_required or [],
        requires_local_work_auth=job.requires_local_work_auth,
        cv_embedding=cv_vec,
        job_embedding=job_vec,
    )

    if cached is None:
        cached = JobMatch(
            user_id=user.id,
            job_id=job.id,
            cv_version_hash=version_hash,
            total_score=breakdown.total_score,
            skill_score=breakdown.skill_score,
            semantic_score=breakdown.semantic_score,
            matched_skills=breakdown.matched_skills,
            missing_required=breakdown.missing_required,
            missing_nice_to_have=breakdown.missing_nice_to_have,
            ai_gap_summary=None,
            computed_at=datetime.now(UTC),
        )
        db.add(cached)
        profile_changed = True
    elif profile_changed or job_changed:
        cached.total_score = breakdown.total_score
        cached.skill_score = breakdown.skill_score
        cached.semantic_score = breakdown.semantic_score
        cached.matched_skills = breakdown.matched_skills
        cached.missing_required = breakdown.missing_required
        cached.missing_nice_to_have = breakdown.missing_nice_to_have
        cached.computed_at = datetime.now(UTC)

    existing_gap = (
        parse_gap_analysis(cached.ai_gap_summary)
        if cached.ai_provider == ai_provider.provider_name
        else None
    )
    needs_ai = include_ai_gap and (
        existing_gap is None
        or existing_gap.language != language
        or cached.ai_provider != ai_provider.provider_name
        or force_refresh_ai
    )
    if needs_ai:
        settings = get_settings()
        anon_profile = build_anonymous_ai_profile_summary(
            skills=profile.skills or [],
            experience_level=profile.experience_level or "intern",
            target_roles=profile.target_roles or [],
            target_regions=profile.target_regions or [],
            spoken_languages=profile.spoken_languages or [],
            sanitized_cv_text=profile.sanitized_cv_text,
            full_name=user.full_name,
            enable_scrubber=settings.enable_pii_scrubber,
        )
        fit_context = {
            "candidate": anon_profile,
            "matched_skills": breakdown.matched_skills,
            "missing_required": breakdown.missing_required,
            "missing_nice_to_have": breakdown.missing_nice_to_have,
            "fit_warnings": breakdown.fit_warnings,
            "total_score": breakdown.total_score,
        }
        gap_output = await ai_provider.generate_gap_analysis(
            job_title=job.title,
            company=job.company,
            fit_context=fit_context,
            language=language,
        )
        gap_output.language = language
        cached.ai_gap_summary = json.dumps(gap_output.model_dump(), ensure_ascii=False)
        cached.ai_provider = _resolve_effective_provider(
            ai_provider, fallback_attr="last_gap_used_fallback"
        )
        cached.computed_at = datetime.now(UTC)
        profile_changed = True

    if auto_commit and (profile_changed or job_changed):
        await db.commit()
        await db.refresh(cached)

    exposed_gap = (
        parse_gap_analysis(cached.ai_gap_summary)
        if cached.ai_provider == ai_provider.provider_name
        else None
    )
    return JobMatchSummaryRead(
        total_score=cached.total_score,
        skill_score=cached.skill_score,
        semantic_score=cached.semantic_score,
        matched_skills=cached.matched_skills,
        missing_required=cached.missing_required,
        missing_nice_to_have=cached.missing_nice_to_have,
        fit_warnings=breakdown.fit_warnings,
        gap_analysis=exposed_gap,
        computed_at=cached.computed_at,
    )
