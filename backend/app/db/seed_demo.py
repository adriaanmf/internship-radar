import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hashing import compute_job_dedup_hash
from app.core.security import hash_password
from app.db.session import dispose_engine, get_session_factory
from app.models.application import Application, ApplicationEvent
from app.models.job import JobOffer
from app.models.profile import CandidateProfile
from app.models.user import User

DEMO_USER_EMAIL = "demo@internship-radar.dev"


async def ensure_demo_seed(db: AsyncSession) -> User:
    """Ensure the fictional demo user, EU/NA demo jobs, and sample applications exist."""
    result = await db.execute(select(User).where(User.email == DEMO_USER_EMAIL))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(str(uuid.uuid4())),
            full_name="Alex Mercer (Demo)",
            is_demo=True,
            is_email_verified=True,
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
        try:
            await db.commit()
            await db.refresh(user)
        except IntegrityError:
            await db.rollback()
            existing_user = (
                await db.execute(select(User).where(User.email == DEMO_USER_EMAIL))
            ).scalar_one()
            user = existing_user

    public_jobs_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(JobOffer)
                .where(JobOffer.created_by_user_id.is_(None))
            )
        ).scalar_one()
    )
    now = datetime.now(UTC)
    seeded_jobs: list[JobOffer] = []

    if public_jobs_count == 0:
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
            offer = JobOffer(
                created_by_user_id=None,
                dedup_hash=dedup,
                published_at=now,
                **item,
            )
            db.add(offer)
            seeded_jobs.append(offer)
        await db.commit()
        for offer in seeded_jobs:
            await db.refresh(offer)

    existing_apps = int(
        (
            await db.execute(
                select(func.count()).select_from(Application).where(Application.user_id == user.id)
            )
        ).scalar_one()
    )
    if existing_apps == 0:
        target_jobs = seeded_jobs[:2]
        if not target_jobs:
            target_jobs = list(
                (
                    await db.execute(
                        select(JobOffer)
                        .where(JobOffer.created_by_user_id.is_(None), JobOffer.is_active.is_(True))
                        .limit(2)
                    )
                )
                .scalars()
                .all()
            )
        sample_statuses = [("preparing", 1), ("applied", 2)]
        for offer, (app_status, prio) in zip(target_jobs, sample_statuses, strict=False):
            app_row = Application(
                user_id=user.id,
                job_id=offer.id,
                status=app_status,
                priority=prio,
                applied_at=now if app_status == "applied" else None,
                deadline_at=offer.deadline_at,
                notes="Demo application preloaded for Kanban preview.",
            )
            db.add(app_row)
            await db.flush()
            db.add(
                ApplicationEvent(
                    application_id=app_row.id,
                    event_type="created",
                    old_status=None,
                    new_status=app_status,
                    note="Seeded demo application",
                )
            )
        await db.commit()

    return user


async def _run_cli_seed() -> None:
    session_factory = get_session_factory()
    async with session_factory() as session:
        user = await ensure_demo_seed(session)
        print(f"Seeded demo user: {user.email}")
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_run_cli_seed())
