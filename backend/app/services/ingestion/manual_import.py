import ipaddress
import re
import socket
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse

import httpx

from app.services.ingestion.base import NormalizedJobData
from app.services.ingestion.classifier import (
    classify_modality,
    classify_region_and_country,
    classify_seniority,
    detect_languages_required,
    detect_local_work_auth,
    extract_deadline_iso,
    strip_html,
)

_HTML_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_MAX_REDIRECTS = 3
_MAX_FETCH_CHARS = 250_000


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        ip_obj = ip_obj.ipv4_mapped
    return (
        ip_obj.is_global
        and not ip_obj.is_private
        and not ip_obj.is_loopback
        and not ip_obj.is_link_local
        and not ip_obj.is_multicast
        and not ip_obj.is_reserved
        and not ip_obj.is_unspecified
    )


def validate_safe_public_url(url: str) -> str:
    """Validate that a URL is HTTP(S) and does not point to private or loopback networks."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL must use http or https with a valid hostname")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1"} or hostname.endswith(".local"):
        raise ValueError("Refusing to fetch private or local hostnames")

    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if not _is_public_ip(ip_obj):
            raise ValueError("Refusing to fetch non-global IP address")
        return url.strip()

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname: {hostname}") from exc

    for entry in addr_info:
        resolved_ip = ipaddress.ip_address(entry[4][0])
        if not _is_public_ip(resolved_ip):
            raise ValueError("Refusing to fetch hostname resolving to non-global IP")

    return url.strip()


async def fetch_job_text_from_url(
    url: str,
    http_client: httpx.AsyncClient | None = None,
) -> tuple[str | None, str]:
    """Fetch a public job posting page safely and return (page_title, plain_text)."""
    safe_url = validate_safe_public_url(url)
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=12.0,
        follow_redirects=False,
        headers={"User-Agent": "InternshipRadar/0.1 (+https://github.com/adriaanmf)"},
    )

    try:
        current_url = safe_url
        body = ""
        for _ in range(_MAX_REDIRECTS + 1):
            response = await client.get(current_url)
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise ValueError("Redirect response missing Location header")
                current_url = validate_safe_public_url(urljoin(current_url, location))
                continue
            response.raise_for_status()
            body = response.text[:_MAX_FETCH_CHARS]
            break
        else:
            raise ValueError("Too many redirects while fetching job URL")
    finally:
        if owns_client:
            await client.aclose()

    title_match = _HTML_TITLE_RE.search(body)
    extracted_title = strip_html(title_match.group(1)) if title_match else None
    plain_text = strip_html(body)
    return extracted_title, plain_text


def build_manual_job_data(
    *,
    raw_text: str,
    url: str | None = None,
    title: str | None = None,
    company: str | None = None,
    location: str | None = None,
    deadline_at: datetime | None = None,
) -> NormalizedJobData:
    """Normalize pasted job description text into a structured job offer."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    inferred_title = title.strip() if title else (lines[0][:120] if lines else "Imported Role")
    inferred_company = company.strip() if company else "Imported Company"
    inferred_location = location.strip() if location else ""

    region, country_code = classify_region_and_country(
        inferred_location,
        raw_text,
        default_region="EU",
    )
    modality = classify_modality(inferred_location, raw_text)
    seniority = classify_seniority(inferred_title, raw_text)
    languages = detect_languages_required(raw_text)
    requires_auth = detect_local_work_auth(raw_text)

    resolved_deadline = deadline_at
    if resolved_deadline is None:
        iso_date = extract_deadline_iso(raw_text)
        if iso_date:
            try:
                resolved_deadline = datetime.fromisoformat(f"{iso_date}T23:59:59+00:00").astimezone(
                    UTC
                )
            except ValueError:
                resolved_deadline = None

    return NormalizedJobData(
        source="manual_import",
        external_id=None,
        url=url,
        title=inferred_title,
        company=inferred_company,
        location=inferred_location,
        region=region,
        country_code=country_code,
        modality=modality,
        seniority=seniority,
        languages_required=languages,
        requires_local_work_auth=requires_auth,
        description_raw=raw_text.strip(),
        deadline_at=resolved_deadline,
        published_at=datetime.now(UTC),
    )
