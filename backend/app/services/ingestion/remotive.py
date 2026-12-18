from datetime import UTC, datetime

import httpx

from app.services.ingestion.base import NormalizedJobData
from app.services.ingestion.classifier import (
    classify_modality,
    classify_region_and_country,
    classify_seniority,
    detect_languages_required,
    detect_local_work_auth,
    is_target_entry_level,
    strip_html,
)

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
_ALLOWED_REGIONS = {"EU", "NA", "REMOTE"}


class RemotiveAdapter:
    """Adapter for Remotive public remote jobs API filtered for EU and North America."""

    name = "remotive"

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        category: str = "software-dev",
    ) -> None:
        self._http_client = http_client
        self._category = category

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "InternshipRadar/0.1 (+https://github.com/adriaanmf)"},
        )

        try:
            response = await client.get(
                REMOTIVE_API_URL,
                params={"category": self._category, "limit": 100},
            )
            response.raise_for_status()
            payload = response.json()
        finally:
            if owns_client:
                await client.aclose()

        items: list[NormalizedJobData] = []
        for row in payload.get("jobs", []):
            normalized = self._parse_row(row)
            if normalized is not None:
                items.append(normalized)
        return items

    def _parse_row(self, row: dict) -> NormalizedJobData | None:
        title = str(row.get("title") or "").strip()
        company = str(row.get("company_name") or "").strip()
        tags = [str(tag) for tag in (row.get("tags") or [])]
        if not title or not company or not is_target_entry_level(title, tags):
            return None

        location = str(row.get("candidate_required_location") or "Remote").strip()
        description_raw = strip_html(str(row.get("description") or ""))

        region, country_code = classify_region_and_country(
            location,
            description_raw,
            default_region="REMOTE" if "worldwide" in location.lower() else "OTHER",
        )
        if region not in _ALLOWED_REGIONS:
            return None

        published_raw = row.get("publication_date")
        published_at: datetime | None = None
        if isinstance(published_raw, str) and published_raw:
            try:
                published_at = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))
                if published_at.tzinfo is None:
                    published_at = published_at.replace(tzinfo=UTC)
            except ValueError:
                published_at = None

        return NormalizedJobData(
            source=self.name,
            external_id=str(row.get("id") or row.get("url") or ""),
            url=row.get("url"),
            title=title,
            company=company,
            location=location,
            region=region,
            country_code=country_code,
            modality=classify_modality(location, description_raw, is_remote=True),
            seniority=classify_seniority(title, description_raw),
            languages_required=detect_languages_required(description_raw),
            requires_local_work_auth=detect_local_work_auth(description_raw),
            description_raw=description_raw,
            published_at=published_at,
        )
