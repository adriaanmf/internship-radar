import asyncio

from app.api.v1.endpoints.ingest import build_adapters
from app.db.session import dispose_engine, get_session_factory
from app.schemas.ingest import IngestRunRequest
from app.services.ingestion.service import IngestionService


async def _main() -> None:
    session_factory = get_session_factory()
    async with session_factory() as session:
        adapters = build_adapters(IngestRunRequest())
        result = await IngestionService(db=session, adapters=adapters).run()
        print(
            f"Ingestion complete: fetched={result.fetched}, "
            f"inserted={result.inserted}, skipped={result.skipped_duplicates}"
        )
        for src in result.sources:
            err = f" error={src.error}" if src.error else ""
            print(
                f"  - {src.source}: fetched={src.fetched}, "
                f"inserted={src.inserted}, skipped={src.skipped_duplicates}{err}"
            )
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_main())
