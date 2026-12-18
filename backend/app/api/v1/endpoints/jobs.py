import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_optional_current_user
from app.core.hashing import compute_job_dedup_hash
from app.db.session import get_db
from app.models.job import JobOffer
from app.models.user import User
from app.schemas.job import JobListResponse, JobOfferCreate, JobOfferRead, JobOfferUpdate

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
        stmt = stmt.where(JobOffer.source == source.lower())
    if has_deadline is True:
        stmt = stmt.where(JobOffer.deadline_at.is_not(None))
    elif has_deadline is False:
        stmt = stmt.where(JobOffer.deadline_at.is_(None))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())

    items_stmt = (
        stmt.order_by(JobOffer.published_at.desc().nulls_last(), JobOffer.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(items_stmt)).scalars().all()

    return JobListResponse(
        items=[JobOfferRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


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
    return JobOfferRead.model_validate(job)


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
