import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_optional_current_user
from app.api.v1.endpoints.profile import get_or_create_profile
from app.core.hashing import compute_job_dedup_hash
from app.db.session import get_db
from app.models.job import JobOffer
from app.models.user import User
from app.schemas.job import (
    JobImportRequest,
    JobListResponse,
    JobOfferCreate,
    JobOfferRead,
    JobOfferUpdate,
)
from app.schemas.match import AnalyzeJobRequest, JobMatchSummaryRead
from app.services.ai.factory import get_ai_provider
from app.services.ingestion.manual_import import (
    build_manual_job_data,
    fetch_job_text_from_url,
)
from app.services.matching.service import (
    ensure_profile_embedding,
    get_or_compute_job_match,
    prewarm_job_embeddings,
    profile_has_matching_input,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _visibility_filter(stmt: Select, current_user: User | None) -> Select:
    if current_user is None:
        return stmt.where(JobOffer.created_by_user_id.is_(None))
    return stmt.where(
        or_(
            JobOffer.created_by_user_id.is_(None),
            JobOffer.created_by_user_id == current_user.id,
        )
    )


@router.get("", response_model=JobListResponse, summary="List paginated job offers with filters")
async def list_jobs(
    query: str | None = Query(default=None, max_length=200),
    region: str | None = Query(default=None, max_length=16),
    country: str | None = Query(default=None, max_length=8),
    seniority: str | None = Query(default=None, max_length=32),
    modality: str | None = Query(default=None, max_length=32),
    source: str | None = Query(default=None, max_length=64),
    has_deadline: bool | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    sort_by: Literal["recent", "match"] = Query(default="recent"),
    is_active: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobListResponse:
    stmt = select(JobOffer).where(JobOffer.is_active == is_active)
    stmt = _visibility_filter(stmt, current_user)

    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                JobOffer.title.ilike(pattern),
                JobOffer.company.ilike(pattern),
                JobOffer.location.ilike(pattern),
                JobOffer.description_raw.ilike(pattern),
            )
        )
    if region:
        stmt = stmt.where(JobOffer.region == region.upper())
    if country:
        stmt = stmt.where(JobOffer.country_code == country.upper())
    if seniority:
        stmt = stmt.where(JobOffer.seniority == seniority.lower())
    if modality:
        stmt = stmt.where(JobOffer.modality == modality.lower())
    if source:
        src = source.strip().lower()
        stmt = stmt.where(
            or_(
                JobOffer.source == src,
                JobOffer.source.startswith(f"{src}:"),
            )
        )
    if has_deadline is True:
        stmt = stmt.where(JobOffer.deadline_at.is_not(None))
    elif has_deadline is False:
        stmt = stmt.where(JobOffer.deadline_at.is_(None))

    profile = await get_or_create_profile(current_user, db) if current_user is not None else None
    has_matching_input = profile_has_matching_input(profile) if profile is not None else False
    ai_provider = get_ai_provider() if current_user is not None else None

    if (
        current_user is not None
        and profile is not None
        and ai_provider is not None
        and not has_matching_input
    ):
        profile_cleared = await ensure_profile_embedding(profile, current_user, ai_provider)
        if profile_cleared:
            await db.commit()
        if min_score is not None and min_score > 0.0:
            return JobListResponse(items=[], total=0, page=page, page_size=page_size)

    if (
        current_user is not None
        and profile is not None
        and ai_provider is not None
        and has_matching_input
        and (min_score is not None or sort_by == "match")
    ):
        ordered = stmt.order_by(
            JobOffer.published_at.desc().nulls_last(),
            JobOffer.created_at.desc(),
        )
        all_rows = list((await db.execute(ordered)).scalars().all())
        await ensure_profile_embedding(profile, current_user, ai_provider)
        await prewarm_job_embeddings(all_rows, ai_provider, max_jobs=40)

        scored_items: list[JobOfferRead] = []
        for row in all_rows:
            match_summary = await get_or_compute_job_match(
                db=db,
                user=current_user,
                profile=profile,
                job=row,
                ai_provider=ai_provider,
                include_ai_gap=False,
                allow_reembed_job=False,
                allow_reembed_profile=False,
                auto_commit=False,
            )
            if min_score is not None and match_summary.total_score < min_score:
                continue
            item = JobOfferRead.model_validate(row)
            item.match = match_summary
            scored_items.append(item)

        if all_rows:
            await db.commit()

        if sort_by == "match":
            scored_items.sort(
                key=lambda item: item.match.total_score if item.match else -1.0,
                reverse=True,
            )

        total = len(scored_items)
        start = (page - 1) * page_size
        return JobListResponse(
            items=scored_items[start : start + page_size],
            total=total,
            page=page,
            page_size=page_size,
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())

    items_stmt = (
        stmt.order_by(JobOffer.published_at.desc().nulls_last(), JobOffer.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).scalars().all()

    items: list[JobOfferRead] = []
    if (
        current_user is not None
        and profile is not None
        and ai_provider is not None
        and has_matching_input
        and rows
    ):
        await ensure_profile_embedding(profile, current_user, ai_provider)
        await prewarm_job_embeddings(rows, ai_provider)
        for row in rows:
            item = JobOfferRead.model_validate(row)
            item.match = await get_or_compute_job_match(
                db=db,
                user=current_user,
                profile=profile,
                job=row,
                ai_provider=ai_provider,
                include_ai_gap=False,
                allow_reembed_job=False,
                allow_reembed_profile=False,
                auto_commit=False,
            )
            items.append(item)
        await db.commit()
    else:
        items = [JobOfferRead.model_validate(row) for row in rows]

    return JobListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/import",
    response_model=JobOfferRead,
    status_code=status.HTTP_201_CREATED,
    summary="Import a job offer from pasted text or a public URL",
)
async def import_job(
    payload: JobImportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobOfferRead:
    raw_text = (payload.raw_text or "").strip()
    extracted_title = payload.title

    if not raw_text:
        if not payload.url:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide either raw_text or a public url to import a job",
            )
        try:
            fetched_title, fetched_text = await fetch_job_text_from_url(payload.url)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Could not fetch job text from URL (site may block bots). "
                    "Please paste the job description text directly."
                ),
            ) from exc

        raw_text = fetched_text
        if not extracted_title and fetched_title:
            extracted_title = fetched_title[:255]

    normalized = build_manual_job_data(
        raw_text=raw_text,
        url=payload.url,
        title=extracted_title,
        company=payload.company,
        location=payload.location,
        deadline_at=payload.deadline_at,
    )
    dedup_hash = compute_job_dedup_hash(
        source=normalized.source,
        title=normalized.title,
        company=normalized.company,
        url=normalized.url,
        external_id=normalized.external_id,
        owner_user_id=current_user.id,
    )
    existing = await db.execute(select(JobOffer).where(JobOffer.dedup_hash == dedup_hash))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job offer has already been imported",
        )

    job = JobOffer(
        created_by_user_id=current_user.id,
        source=normalized.source,
        external_id=normalized.external_id,
        dedup_hash=dedup_hash,
        url=normalized.url,
        title=normalized.title[:255],
        company=normalized.company[:255],
        location=normalized.location[:255],
        region=normalized.region,
        country_code=normalized.country_code,
        modality=normalized.modality,
        seniority=normalized.seniority,
        languages_required=normalized.languages_required,
        requires_local_work_auth=normalized.requires_local_work_auth,
        description_raw=normalized.description_raw,
        deadline_at=normalized.deadline_at,
        published_at=normalized.published_at,
    )
    db.add(job)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job offer has already been imported",
        ) from exc
    await db.refresh(job)

    profile = await get_or_create_profile(current_user, db)
    result = JobOfferRead.model_validate(job)
    if profile_has_matching_input(profile):
        ai_provider = get_ai_provider()
        result.match = await get_or_compute_job_match(
            db=db,
            user=current_user,
            profile=profile,
            job=job,
            ai_provider=ai_provider,
            include_ai_gap=False,
        )
    return result


@router.get("/{job_id}", response_model=JobOfferRead, summary="Get job offer detail")
async def get_job(
    job_id: uuid.UUID,
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobOfferRead:
    stmt = select(JobOffer).where(JobOffer.id == job_id)
    stmt = _visibility_filter(stmt, current_user)
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job offer not found",
        )
    item = JobOfferRead.model_validate(job)
    if current_user is not None:
        profile = await get_or_create_profile(current_user, db)
        if profile_has_matching_input(profile):
            item.match = await get_or_compute_job_match(
                db=db,
                user=current_user,
                profile=profile,
                job=job,
                ai_provider=get_ai_provider(),
                include_ai_gap=False,
            )
    return item


@router.post(
    "/{job_id}/analyze",
    response_model=JobMatchSummaryRead,
    summary="Generate or retrieve cached AI gap analysis for a job offer",
)
async def analyze_job_match(
    job_id: uuid.UUID,
    payload: AnalyzeJobRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobMatchSummaryRead:
    stmt = select(JobOffer).where(JobOffer.id == job_id)
    stmt = _visibility_filter(stmt, current_user)
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job offer not found",
        )

    req = payload or AnalyzeJobRequest()
    profile = await get_or_create_profile(current_user, db)
    if not profile_has_matching_input(profile):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Add skills or upload your CV before running AI gap analysis",
        )
    return await get_or_compute_job_match(
        db=db,
        user=current_user,
        profile=profile,
        job=job,
        ai_provider=get_ai_provider(),
        include_ai_gap=True,
        language=req.language,
        force_refresh_ai=req.force_refresh,
    )


@router.post(
    "",
    response_model=JobOfferRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a manual job offer scoped to the current user",
)
async def create_job(
    payload: JobOfferCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobOfferRead:
    dedup_hash = compute_job_dedup_hash(
        source=payload.source,
        title=payload.title,
        company=payload.company,
        url=payload.url,
        external_id=payload.external_id,
        owner_user_id=current_user.id,
    )
    existing = await db.execute(select(JobOffer).where(JobOffer.dedup_hash == dedup_hash))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job offer already exists in your list",
        )

    job = JobOffer(
        created_by_user_id=current_user.id,
        source=payload.source.strip().lower(),
        external_id=payload.external_id,
        dedup_hash=dedup_hash,
        url=payload.url,
        title=payload.title.strip(),
        company=payload.company.strip(),
        location=payload.location.strip(),
        region=payload.region,
        country_code=payload.country_code.upper() if payload.country_code else None,
        modality=payload.modality,
        seniority=payload.seniority,
        languages_required=payload.languages_required,
        requires_local_work_auth=payload.requires_local_work_auth,
        description_raw=payload.description_raw,
        deadline_at=payload.deadline_at,
        published_at=payload.published_at,
    )
    db.add(job)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job offer already exists in your list",
        ) from exc
    await db.refresh(job)
    return JobOfferRead.model_validate(job)


@router.patch("/{job_id}", response_model=JobOfferRead, summary="Update a user-owned job offer")
async def update_job(
    job_id: uuid.UUID,
    payload: JobOfferUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobOfferRead:
    result = await db.execute(
        select(JobOffer).where(
            JobOffer.id == job_id,
            JobOffer.created_by_user_id == current_user.id,
        )
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job offer not found or not owned by current user",
        )

    updates = payload.model_dump(exclude_unset=True)
    for text_field in ("title", "company", "location"):
        if text_field in updates and updates[text_field] is not None:
            updates[text_field] = updates[text_field].strip()
    if "country_code" in updates and updates["country_code"] is not None:
        updates["country_code"] = updates["country_code"].upper()

    for field, value in updates.items():
        setattr(job, field, value)

    if "title" in updates or "description_raw" in updates:
        job.parsed_requirements = None
        job.job_embedding = None
        job.embedding_provider = None

    if any(k in updates for k in ("title", "company", "url")):
        job.dedup_hash = compute_job_dedup_hash(
            source=job.source,
            title=job.title,
            company=job.company,
            url=job.url,
            external_id=job.external_id,
            owner_user_id=current_user.id,
        )

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another job offer with these details already exists in your list",
        ) from exc
    await db.refresh(job)
    return JobOfferRead.model_validate(job)


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user-owned job offer",
)
async def delete_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    result = await db.execute(
        select(JobOffer).where(
            JobOffer.id == job_id,
            JobOffer.created_by_user_id == current_user.id,
        )
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job offer not found or not owned by current user",
        )

    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
