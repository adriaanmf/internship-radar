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

GREENHOUSE_BOARD_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
DEFAULT_GREENHOUSE_BOARDS = ["gitlab", "canonical", "datadog"]


class GreenhouseAdapter:
    """Adapter for official public Greenhouse job board JSON APIs."""

    name = "greenhouse"

    def __init__(
        self,
        boards: list[str] | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._boards = boards if boards is not None else list(DEFAULT_GREENHOUSE_BOARDS)
        self._http_client = http_client

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        if not self._boards:
            return []

        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "InternshipRadar/0.1 (+https://github.com/adriaanmf)"},
        )

        items: list[NormalizedJobData] = []
        try:
            for board in self._boards:
                url = GREENHOUSE_BOARD_URL.format(board=board)
                response = await client.get(url, params={"content": "true"})
                response.raise_for_status()
                payload = response.json()
                for row in payload.get("jobs", []):
                    normalized = self._parse_row(board, row)
                    if normalized is not None:
                        items.append(normalized)
        finally:
            if owns_client:
                await client.aclose()

        return items

    def _parse_row(self, board: str, row: dict) -> NormalizedJobData | None:
        title = str(row.get("title") or "").strip()
        if not title or not is_target_entry_level(title):
            return None

        location_obj = row.get("location") or {}
        location = str(location_obj.get("name") or "").strip()
        description_raw = strip_html(str(row.get("content") or ""))
        region, country_code = classify_region_and_country(
            location,
            description_raw,
            default_region="OTHER",
        )
        if region not in {"EU", "NA", "REMOTE"}:
            return None

        updated_raw = row.get("updated_at")
        published_at: datetime | None = None
        if isinstance(updated_raw, str) and updated_raw:
            try:
                published_at = datetime.fromisoformat(updated_raw.replace("Z", "+00:00"))
                if published_at.tzinfo is None:
                    published_at = published_at.replace(tzinfo=UTC)
            except ValueError:
                published_at = None

        return NormalizedJobData(
            source=f"{self.name}:{board}",
            external_id=str(row.get("id") or row.get("absolute_url") or ""),
            url=row.get("absolute_url"),
            title=title,
            company=board.replace("-", " ").title(),
            location=location,
            region=region,
            country_code=country_code,
            modality=classify_modality(location, description_raw),
            seniority=classify_seniority(title, description_raw),
            languages_required=detect_languages_required(description_raw),
            requires_local_work_auth=detect_local_work_auth(description_raw),
            description_raw=description_raw,
            published_at=published_at,
        )
