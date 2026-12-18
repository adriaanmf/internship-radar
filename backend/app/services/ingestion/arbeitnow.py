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

ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"


class ArbeitnowAdapter:
    """Adapter for Arbeitnow public job board API (strong EU/Germany coverage)."""

    name = "arbeitnow"

    def __init__(self, http_client: httpx.AsyncClient | None = None, max_pages: int = 2) -> None:
        self._http_client = http_client
        self._max_pages = max_pages

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        items: list[NormalizedJobData] = []
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "InternshipRadar/0.1 (+https://github.com/adriaanmf)"},
        )

        try:
            for page in range(1, self._max_pages + 1):
                response = await client.get(ARBEITNOW_API_URL, params={"page": page})
                response.raise_for_status()
                payload = response.json()
                rows = payload.get("data", [])
                if not rows:
                    break
                for row in rows:
                    normalized = self._parse_row(row)
                    if normalized is not None:
                        items.append(normalized)
        finally:
            if owns_client:
                await client.aclose()

        return items

    def _parse_row(self, row: dict) -> NormalizedJobData | None:
        title = str(row.get("title") or "").strip()
        company = str(row.get("company_name") or "").strip()
        tags = [str(tag) for tag in (row.get("tags") or [])]
        if not title or not company or not is_target_entry_level(title, tags):
            return None

        location = str(row.get("location") or "").strip()
        description_raw = strip_html(str(row.get("description") or ""))
        region, country_code = classify_region_and_country(
            location,
            description_raw,
            default_region="EU",
        )
        modality = classify_modality(
            location,
            description_raw,
            is_remote=bool(row.get("remote")),
        )
        created_ts = row.get("created_at")
        published_at = (
            datetime.fromtimestamp(int(created_ts), tz=UTC)
            if isinstance(created_ts, int | float)
            else None
        )

        return NormalizedJobData(
            source=self.name,
            external_id=str(row.get("slug") or row.get("url") or ""),
            url=row.get("url"),
            title=title,
            company=company,
            location=location,
            region=region,
            country_code=country_code,
            modality=modality,
            seniority=classify_seniority(title, description_raw),
            languages_required=detect_languages_required(description_raw),
            requires_local_work_auth=detect_local_work_auth(description_raw),
            description_raw=description_raw,
            published_at=published_at,
        )
