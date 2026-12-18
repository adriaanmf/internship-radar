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

LEVER_BOARD_URL = "https://api.lever.co/v0/postings/{company}"
DEFAULT_LEVER_COMPANIES = ["mistral", "wealthsimple"]


class LeverAdapter:
    """Adapter for official public Lever postings JSON APIs."""

    name = "lever"

    def __init__(
        self,
        companies: list[str] | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._companies = companies if companies is not None else list(DEFAULT_LEVER_COMPANIES)
        self._http_client = http_client

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        if not self._companies:
            return []

        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "InternshipRadar/0.1 (+https://github.com/adriaanmf)"},
        )

        items: list[NormalizedJobData] = []
        succeeded = 0
        last_error: Exception | None = None
        try:
            for company_slug in self._companies:
                url = LEVER_BOARD_URL.format(company=company_slug)
                try:
                    response = await client.get(url, params={"mode": "json"})
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    last_error = exc
                    continue
                succeeded += 1
                rows = response.json()
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    normalized = self._parse_row(company_slug, row)
                    if normalized is not None:
                        items.append(normalized)
        finally:
            if owns_client:
                await client.aclose()

        if succeeded == 0 and last_error is not None:
            raise last_error
        return items

    def _parse_row(self, company_slug: str, row: dict) -> NormalizedJobData | None:
        title = str(row.get("text") or "").strip()
        if not title or not is_target_entry_level(title):
            return None

        categories = row.get("categories") or {}
        location = str(categories.get("location") or "").strip()
        workplace_type = str(row.get("workplaceType") or "").lower()
        raw_desc = str(row.get("descriptionPlain") or row.get("description") or "")
        description_raw = strip_html(raw_desc)

        region, country_code = classify_region_and_country(
            location,
            description_raw,
            default_region="OTHER",
        )
        if region not in {"EU", "NA", "REMOTE"}:
            return None

        created_ms = row.get("createdAt")
        published_at = (
            datetime.fromtimestamp(int(created_ms) / 1000, tz=UTC)
            if isinstance(created_ms, int | float)
            else None
        )

        return NormalizedJobData(
            source=f"{self.name}:{company_slug}",
            external_id=str(row.get("id") or row.get("hostedUrl") or ""),
            url=row.get("hostedUrl"),
            title=title,
            company=company_slug.replace("-", " ").title(),
            location=location,
            region=region,
            country_code=country_code,
            modality=classify_modality(
                location,
                description_raw,
                is_remote=workplace_type == "remote",
            ),
            seniority=classify_seniority(title, description_raw),
            languages_required=detect_languages_required(description_raw),
            requires_local_work_auth=detect_local_work_auth(description_raw),
            description_raw=description_raw,
            published_at=published_at,
        )
