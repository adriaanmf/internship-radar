from typing import Literal

from pydantic import BaseModel, Field

SourceName = Literal["arbeitnow", "remotive", "greenhouse", "lever"]


class IngestRunRequest(BaseModel):
    sources: list[SourceName] = Field(
        default_factory=lambda: ["arbeitnow", "remotive", "greenhouse", "lever"]
    )
    greenhouse_boards: list[str] | None = None
    lever_companies: list[str] | None = None


class SourceIngestionStatsRead(BaseModel):
    source: str
    fetched: int
    inserted: int
    skipped_duplicates: int
    error: str | None = None


class IngestRunResponse(BaseModel):
    fetched: int
    inserted: int
    skipped_duplicates: int
    sources: list[SourceIngestionStatsRead]
