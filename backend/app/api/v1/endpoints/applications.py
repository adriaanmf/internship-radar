import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.deps import get_current_user
from app.db.session import get_db
from app.models.application import Application, ApplicationEvent
from app.models.job import JobOffer
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationStatus,
    ApplicationUpdate,
)
from app.services.calendar.ics_exporter import generate_applications_ics

router = APIRouter(prefix="/applications", tags=["applications"])


async def _load_user_application(
    application_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession,
) -> Application | None:
    result = await db.execute(
        select(Application)
        .options(selectinload(Application.job), selectinload(Application.events))
        .execution_options(populate_existing=True)
        .where(Application.id == application_id, Application.user_id == user_id)
    )
    return result.scalar_one_or_none()


@router.get("", response_model=list[ApplicationRead], summary="List tracked applications")
async def list_applications(
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    upcoming_deadlines_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApplicationRead]:
    stmt = (
        select(Application)
        .options(selectinload(Application.job), selectinload(Application.events))
        .where(Application.user_id == current_user.id)
    )
    if status_filter is not None:
        stmt = stmt.where(Application.status == status_filter)
    if upcoming_deadlines_only:
        stmt = stmt.where(
            Application.deadline_at.is_not(None),
            Application.deadline_at >= datetime.now(UTC),
        )

    stmt = stmt.order_by(
        Application.deadline_at.asc().nulls_last(),
        Application.updated_at.desc(),
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [ApplicationRead.model_validate(row) for row in rows]


@router.get("/calendar.ics", summary="Export application deadlines and follow-ups as iCalendar")
async def export_applications_calendar(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    stmt = (
        select(Application)
        .options(selectinload(Application.job))
        .where(Application.user_id == current_user.id)
        .order_by(Application.deadline_at.asc().nulls_last())
    )
    rows = (await db.execute(stmt)).scalars().all()
    ics_content = generate_applications_ics(list(rows))
    return Response(
        content=ics_content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="internship-deadlines.ics"'},
    )


@router.post(
    "",
    response_model=ApplicationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Start tracking a job application",
)
async def create_application(
    payload: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationRead:
    job_result = await db.execute(
        select(JobOffer).where(
            JobOffer.id == payload.job_id,
            or_(
                JobOffer.created_by_user_id.is_(None),
                JobOffer.created_by_user_id == current_user.id,
            ),
        )
    )
    job = job_result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job offer not found",
        )

    applied_at = datetime.now(UTC) if payload.status == "applied" else None
    application = Application(
        user_id=current_user.id,
        job_id=job.id,
        status=payload.status,
        priority=payload.priority,
        applied_at=applied_at,
        deadline_at=payload.deadline_at or job.deadline_at,
        notes=payload.notes,
        next_action_at=payload.next_action_at,
    )
    db.add(application)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already tracking an application for this job",
        ) from exc

    initial_event = ApplicationEvent(
        application_id=application.id,
        event_type="created",
        old_status=None,
        new_status=payload.status,
        note=payload.notes,
    )
    db.add(initial_event)
    await db.commit()

    loaded = await _load_user_application(application.id, current_user.id, db)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reload created application",
        )
    return ApplicationRead.model_validate(loaded)


@router.get("/{application_id}", response_model=ApplicationRead, summary="Get application detail")
async def get_application(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationRead:
    application = await _load_user_application(application_id, current_user.id, db)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    return ApplicationRead.model_validate(application)


@router.patch(
    "/{application_id}",
    response_model=ApplicationRead,
    summary="Update application Kanban status, notes, or deadline",
)
async def update_application(
    application_id: uuid.UUID,
    payload: ApplicationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationRead:
    application = await _load_user_application(application_id, current_user.id, db)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    updates = payload.model_dump(exclude_unset=True)
    event_note = updates.pop("event_note", None)
    old_status = application.status
    new_status = updates.get("status")
    changed_fields = {
        field: value for field, value in updates.items() if getattr(application, field) != value
    }

    for field, value in changed_fields.items():
        setattr(application, field, value)

    if new_status == "applied" and application.applied_at is None:
        application.applied_at = datetime.now(UTC)

    if new_status is not None and new_status != old_status:
        db.add(
            ApplicationEvent(
                application_id=application.id,
                event_type="status_changed",
                old_status=old_status,
                new_status=new_status,
                note=event_note,
            )
        )
    elif changed_fields or event_note:
        db.add(
            ApplicationEvent(
                application_id=application.id,
                event_type="updated",
                old_status=old_status,
                new_status=old_status,
                note=event_note or changed_fields.get("notes"),
            )
        )

    await db.commit()
    reloaded = await _load_user_application(application.id, current_user.id, db)
    if reloaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reload updated application",
        )
    return ApplicationRead.model_validate(reloaded)


@router.delete(
    "/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a tracked application",
)
async def delete_application(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    application = await _load_user_application(application_id, current_user.id, db)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    await db.delete(application)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
