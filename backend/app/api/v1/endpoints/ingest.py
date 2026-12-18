import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.ingest import IngestRunRequest, IngestRunResponse, SourceIngestionStatsRead
from app.services.ingestion.arbeitnow import ArbeitnowAdapter
from app.services.ingestion.base import JobSourceAdapter
from app.services.ingestion.greenhouse import GreenhouseAdapter
from app.services.ingestion.lever import LeverAdapter
from app.services.ingestion.remotive import RemotiveAdapter
from app.services.ingestion.service import IngestionService

router = APIRouter(prefix="/ingest", tags=["ingest"])


def build_adapters(payload: IngestRunRequest) -> list[JobSourceAdapter]:
    adapters: list[JobSourceAdapter] = []
    for source in payload.sources:
        if source == "arbeitnow":
            adapters.append(ArbeitnowAdapter())
        elif source == "remotive":
            adapters.append(RemotiveAdapter())
        elif source == "greenhouse":
            adapters.append(GreenhouseAdapter(boards=payload.greenhouse_boards))
        elif source == "lever":
            adapters.append(LeverAdapter(companies=payload.lever_companies))
    return adapters


@router.post(
    "/run",
    response_model=IngestRunResponse,
    summary="Trigger scheduled ingestion from configured public job boards",
)
async def run_ingestion(
    payload: IngestRunRequest | None = None,
    x_ingest_token: str | None = Header(default=None, alias="X-Ingest-Token"),
    db: AsyncSession = Depends(get_db),
) -> IngestRunResponse:
    settings = get_settings()
    if not x_ingest_token or not secrets.compare_digest(
        x_ingest_token, settings.ingest_cron_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing ingestion token",
        )

    request_data = payload or IngestRunRequest()
    adapters = build_adapters(request_data)
    result = await IngestionService(db=db, adapters=adapters).run()

    return IngestRunResponse(
        fetched=result.fetched,
        inserted=result.inserted,
        skipped_duplicates=result.skipped_duplicates,
        sources=[
            SourceIngestionStatsRead(
                source=s.source,
                fetched=s.fetched,
                inserted=s.inserted,
                skipped_duplicates=s.skipped_duplicates,
                error=s.error,
            )
            for s in result.sources
        ],
    )
