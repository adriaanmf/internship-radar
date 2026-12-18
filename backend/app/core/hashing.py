import hashlib
import re
import uuid


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.strip().lower())


def compute_job_dedup_hash(
    *,
    source: str,
    title: str,
    company: str,
    url: str | None = None,
    external_id: str | None = None,
    owner_user_id: uuid.UUID | None = None,
) -> str:
    """Compute a deterministic SHA-256 deduplication hash for a job offer."""
    owner_scope = str(owner_user_id) if owner_user_id else "public"
    if external_id:
        raw_key = f"{owner_scope}|{_normalize_text(source)}|{_normalize_text(external_id)}"
    else:
        raw_key = (
            f"{owner_scope}|{_normalize_text(company)}|"
            f"{_normalize_text(title)}|{_normalize_text(url)}"
        )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
