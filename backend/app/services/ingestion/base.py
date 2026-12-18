from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class NormalizedJobData:
    source: str
    external_id: str | None
    url: str | None
    title: str
    company: str
    location: str = ""
    region: str = "EU"
    country_code: str | None = None
    modality: str = "onsite"
    seniority: str = "intern"
    languages_required: list[str] = field(default_factory=list)
    requires_local_work_auth: bool = False
    description_raw: str = ""
    parsed_requirements: dict | None = None
    deadline_at: datetime | None = None
    published_at: datetime | None = None


class JobSourceAdapter(Protocol):
    name: str

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        """Fetch and normalize job offers from this source."""
        ...
