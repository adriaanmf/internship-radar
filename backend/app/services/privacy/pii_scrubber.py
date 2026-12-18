import re
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-]?){2,4}\d{2,4}(?!\w)")
_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'\)\]]+", re.IGNORECASE)
_SOCIAL_HANDLE_RE = re.compile(
    r"\b(?:linkedin\.com/in/|github\.com/|gitlab\.com/)[^\s,;\)\]]+",
    re.IGNORECASE,
)
_ADDRESS_LINE_RE = re.compile(
    r"(?im)^.*(?:\b(?:calle|avenida|av\.|street|st\.|road|rd\.|blvd|apt\.?|suite|"
    r"postal code|zip|c\.p\.)\b|\b\d{5}(?:-\d{4})?\b).*$"
)
_YEAR_RANGE_RE = re.compile(r"^(?:19|20)\d{2}[\s.\-/–—]+(?:19|20)\d{2}$")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def scrub_pii(text: str, *, full_name: str | None = None) -> str:
    """Deterministically redact personal identifiers from CV text before storage or AI calls."""
    if not text:
        return ""

    sanitized = text

    # Scrub emails, URLs, and addresses BEFORE name tokens so domain/path tokens are cleanly masked
    sanitized = _EMAIL_RE.sub("[EMAIL]", sanitized)
    sanitized = _URL_RE.sub("[LINK]", sanitized)
    sanitized = _SOCIAL_HANDLE_RE.sub("[LINK]", sanitized)
    sanitized = _ADDRESS_LINE_RE.sub("[ADDRESS]", sanitized)

    def _replace_phone(match: re.Match[str]) -> str:
        raw_span = match.group(0)
        stripped = raw_span.strip("()[] ")
        if _YEAR_RANGE_RE.fullmatch(stripped):
            return raw_span
        digits = re.sub(r"\D", "", stripped)
        if len(digits) < 8:
            return raw_span
        return "[PHONE]"

    sanitized = _PHONE_RE.sub(_replace_phone, sanitized)

    if full_name and full_name.strip():
        clean_name = full_name.strip()
        sanitized = re.sub(
            rf"(?<!\w){re.escape(clean_name)}(?!\w)",
            "[CANDIDATE]",
            sanitized,
            flags=re.IGNORECASE,
        )
        # Also redact multi-part name tokens (>= 3 chars) when appearing in header lines (first 5)
        tokens = [tok for tok in re.split(r"\s+", clean_name) if len(tok) >= 3]
        if len(tokens) >= 2:
            lines = sanitized.splitlines()
            for idx in range(min(5, len(lines))):
                for tok in tokens:
                    lines[idx] = re.sub(
                        rf"(?<!\w){re.escape(tok)}(?!\w)",
                        "[CANDIDATE]",
                        lines[idx],
                        flags=re.IGNORECASE,
                    )
            sanitized = "\n".join(lines)

    sanitized = _MULTI_SPACE_RE.sub(" ", sanitized)
    return "\n".join(line.strip() for line in sanitized.splitlines() if line.strip())


def build_anonymous_ai_profile_summary(
    *,
    skills: list[str],
    experience_level: str,
    target_roles: list[str],
    target_regions: list[str],
    spoken_languages: list[str],
    sanitized_cv_text: str | None,
    full_name: str | None = None,
    enable_scrubber: bool = True,
) -> dict[str, Any]:
    """Construct a zero-PII technical summary safe to transmit to remote AI providers."""
    safe_cv_excerpt = sanitized_cv_text or ""
    if enable_scrubber and safe_cv_excerpt:
        safe_cv_excerpt = scrub_pii(safe_cv_excerpt, full_name=full_name)

    return {
        "skills": skills,
        "experience_level": experience_level,
        "target_roles": target_roles,
        "target_regions": target_regions,
        "spoken_languages": spoken_languages,
        "technical_summary": safe_cv_excerpt[:2500],
    }
