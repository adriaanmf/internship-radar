import html
import re

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"[ \t]+")
_NEWLINES_RE = re.compile(r"\n{3,}")

_INTERN_PATTERNS = re.compile(
    r"\b(intern|internship|internships|pr[aá]cticas|becario|werkstudent|"
    r"working student|stagiaire|stage|apprentice|co-op|coop)\b",
    re.IGNORECASE,
)
_COOP_PATTERN = re.compile(r"\b(co-op|coop)\b", re.IGNORECASE)
_NEW_GRAD_PATTERNS = re.compile(
    r"\b(new grad|graduate|grad program|trainee)\b",
    re.IGNORECASE,
)
_JUNIOR_PATTERNS = re.compile(
    r"\b(junior|jr\.?|entry[- ]level|associate)\b",
    re.IGNORECASE,
)

_EU_COUNTRY_KEYWORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(spain|espa[nñ]a|madrid|barcelona|valencia|malaga|seville)\b", re.I), "ES"),
    (
        re.compile(r"\b(germany|deutschland|berlin|munich|m[uü]nchen|hamburg|frankfurt)\b", re.I),
        "DE",
    ),
    (re.compile(r"\b(france|paris|lyon|toulouse)\b", re.I), "FR"),
    (re.compile(r"\b(netherlands|amsterdam|rotterdam|utrecht|eindhoven)\b", re.I), "NL"),
    (re.compile(r"\b(united kingdom|uk|london|manchester|edinburgh|cambridge)\b", re.I), "GB"),
    (re.compile(r"\b(ireland|dublin|cork)\b", re.I), "IE"),
    (re.compile(r"\b(portugal|lisbon|lisboa|porto)\b", re.I), "PT"),
    (re.compile(r"\b(italy|italia|milan|milano|rome|turin)\b", re.I), "IT"),
    (re.compile(r"\b(poland|warsaw|krakow|wroclaw)\b", re.I), "PL"),
    (re.compile(r"\b(sweden|stockholm|gothenburg)\b", re.I), "SE"),
    (re.compile(r"\b(switzerland|zurich|z[uü]rich|geneva|lausanne)\b", re.I), "CH"),
    (re.compile(r"\b(belgium|brussels|antwerp)\b", re.I), "BE"),
    (re.compile(r"\b(austria|vienna|wien)\b", re.I), "AT"),
]

_NA_COUNTRY_KEYWORDS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(canada|toronto|vancouver|montreal|ottawa|waterloo|calgary)\b",
            re.I,
        ),
        "CA",
    ),
    (
        re.compile(
            r"\b(united states|usa|u\.s\.a\.?|us only|san francisco|new york|nyc|"
            r"seattle|austin|boston|chicago|los angeles|california|texas)\b",
            re.I,
        ),
        "US",
    ),
]

_EU_REGION_RE = re.compile(r"\b(europe|european union|eu|emea)\b", re.IGNORECASE)
_NA_REGION_RE = re.compile(r"\b(north america|americas)\b", re.IGNORECASE)
_REMOTE_RE = re.compile(r"\b(remote|teletrabajo|remoto|work from home|wfh)\b", re.IGNORECASE)
_HYBRID_RE = re.compile(r"\b(hybrid|h[ií]brido)\b", re.IGNORECASE)

_WORK_AUTH_RE = re.compile(
    r"(no visa sponsorship|without sponsorship|unable to sponsor|"
    r"not able to sponsor|must be authorized to work|must have the right to work|"
    r"work authorization required|citizen or permanent resident)",
    re.IGNORECASE,
)

_LANGUAGE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(english|ingl[eé]s)\b", re.IGNORECASE), "English"),
    (re.compile(r"\b(spanish|espa[nñ]ol)\b", re.IGNORECASE), "Spanish"),
    (re.compile(r"\b(german|deutsch|alem[aá]n)\b", re.IGNORECASE), "German"),
    (re.compile(r"\b(french|fran[cç]ais|franc[eé]s)\b", re.IGNORECASE), "French"),
    (re.compile(r"\b(dutch|nederlands)\b", re.IGNORECASE), "Dutch"),
]

_DEADLINE_RE = re.compile(
    r"(?:deadline|apply by|closing date|closes on)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)


def strip_html(raw_html: str) -> str:
    """Convert HTML job descriptions into clean plain text."""
    if not raw_html:
        return ""
    text = re.sub(r"</?(p|div|li|br|h[1-6]|tr)[^>]*>", "\n", raw_html, flags=re.IGNORECASE)
    text = _HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WHITESPACE_RE.sub(" ", text)
    lines = [line.strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return _NEWLINES_RE.sub("\n\n", cleaned).strip()


def is_target_entry_level(title: str, tags: list[str] | None = None) -> bool:
    """Return True if the job title or tags target internships, co-ops, new grads, or juniors."""
    combined = f"{title} {' '.join(tags or [])}"
    return bool(
        _INTERN_PATTERNS.search(combined)
        or _NEW_GRAD_PATTERNS.search(combined)
        or _JUNIOR_PATTERNS.search(combined)
    )


def classify_seniority(title: str, description: str = "") -> str:
    """Infer normalized seniority: intern | coop | new_grad | junior."""
    if _COOP_PATTERN.search(title):
        return "coop"
    if _INTERN_PATTERNS.search(title):
        return "intern"
    if _NEW_GRAD_PATTERNS.search(title):
        return "new_grad"
    if _JUNIOR_PATTERNS.search(title):
        return "junior"
    if _COOP_PATTERN.search(description):
        return "coop"
    if _INTERN_PATTERNS.search(description):
        return "intern"
    if _NEW_GRAD_PATTERNS.search(description):
        return "new_grad"
    return "junior"


def classify_region_and_country(
    location: str,
    description: str = "",
    *,
    default_region: str = "EU",
) -> tuple[str, str | None]:
    """Infer target region (EU | NA | REMOTE | OTHER) and ISO-2 country code."""
    for target in (location, description):
        if not target:
            continue
        for pattern, code in _EU_COUNTRY_KEYWORDS:
            if pattern.search(target):
                return "EU", code
        for pattern, code in _NA_COUNTRY_KEYWORDS:
            if pattern.search(target):
                return "NA", code
        if _EU_REGION_RE.search(target):
            return "EU", None
        if _NA_REGION_RE.search(target):
            return "NA", None

    if _REMOTE_RE.search(location):
        return "REMOTE", None
    return default_region, None


def classify_modality(location: str, description: str = "", *, is_remote: bool = False) -> str:
    """Infer work modality: remote | hybrid | onsite."""
    if is_remote:
        return "remote"
    combined = f"{location}\n{description[:800]}"
    if _HYBRID_RE.search(combined):
        return "hybrid"
    if _REMOTE_RE.search(combined):
        return "remote"
    return "onsite"


def detect_languages_required(text: str) -> list[str]:
    """Detect explicitly mentioned spoken/working languages."""
    found: list[str] = []
    for pattern, language in _LANGUAGE_PATTERNS:
        if pattern.search(text) and language not in found:
            found.append(language)
    return found


def detect_local_work_auth(text: str) -> bool:
    """Detect explicit restrictions requiring local work authorization or no sponsorship."""
    return bool(_WORK_AUTH_RE.search(text))


def extract_deadline_iso(text: str) -> str | None:
    """Extract an explicit YYYY-MM-DD deadline date if present."""
    match = _DEADLINE_RE.search(text)
    return match.group(1) if match else None
