from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hashing import compute_job_dedup_hash
from app.models.job import JobOffer
from app.services.ingestion.base import JobSourceAdapter, NormalizedJobData


@dataclass(slots=True)
class SourceIngestionStats:
    source: str
    fetched: int = 0
    inserted: int = 0
    skipped_duplicates: int = 0
    error: str | None = None


@dataclass(slots=True)
class IngestionRunResult:
    fetched: int = 0
    inserted: int = 0
    skipped_duplicates: int = 0
    sources: list[SourceIngestionStats] = field(default_factory=list)


class IngestionService:
    """Coordinate source adapters and persist deduplicated public job offers."""

    def __init__(self, db: AsyncSession, adapters: list[JobSourceAdapter]) -> None:
        self._db = db
        self._adapters = adapters

    async def run(self) -> IngestionRunResult:
        run_result = IngestionRunResult()
        candidates: list[tuple[NormalizedJobData, str, SourceIngestionStats]] = []
        seen_hashes: set[str] = set()

        for adapter in self._adapters:
            stats = SourceIngestionStats(source=adapter.name)
            try:
                rows = await adapter.fetch_jobs()
            except Exception as exc:
                stats.error = str(exc)
                run_result.sources.append(stats)
                continue

            stats.fetched = len(rows)
            run_result.fetched += len(rows)

            for row in rows:
                dedup_hash = compute_job_dedup_hash(
                    source=row.source,
                    title=row.title,
                    company=row.company,
                    url=row.url,
                    external_id=row.external_id,
                    owner_user_id=None,
                )
                if dedup_hash in seen_hashes:
                    stats.skipped_duplicates += 1
                    run_result.skipped_duplicates += 1
                    continue
                seen_hashes.add(dedup_hash)
                candidates.append((row, dedup_hash, stats))

            run_result.sources.append(stats)

        if not candidates:
            return run_result

        existing_hashes = await self._fetch_existing_hashes([item[1] for item in candidates])
        for row, dedup_hash, stats in candidates:
            if dedup_hash in existing_hashes:
                stats.skipped_duplicates += 1
                run_result.skipped_duplicates += 1
                continue

            job = JobOffer(
                created_by_user_id=None,
                source=row.source,
                external_id=row.external_id,
                dedup_hash=dedup_hash,
                url=row.url,
                title=row.title[:255],
                company=row.company[:255],
                location=row.location[:255],
                region=row.region,
                country_code=row.country_code,
                modality=row.modality,
                seniority=row.seniority,
                languages_required=row.languages_required,
                requires_local_work_auth=row.requires_local_work_auth,
                description_raw=row.description_raw,
                parsed_requirements=row.parsed_requirements,
                deadline_at=row.deadline_at,
                published_at=row.published_at,
                is_active=True,
            )
            self._db.add(job)
            stats.inserted += 1
            run_result.inserted += 1

        if run_result.inserted > 0:
            await self._db.commit()

        return run_result

    async def _fetch_existing_hashes(self, hashes: list[str]) -> set[str]:
        if not hashes:
            return set()
        result = await self._db.execute(
            select(JobOffer.dedup_hash).where(JobOffer.dedup_hash.in_(hashes))
        )
        return set(result.scalars().all())
