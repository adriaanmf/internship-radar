import re

# Canonical skill name -> aliases (lowercase)
SKILL_TAXONOMY: dict[str, list[str]] = {
    "Python": ["python", "py", "python3"],
    "FastAPI": ["fastapi", "fast api"],
    "Django": ["django"],
    "Flask": ["flask"],
    "TypeScript": ["typescript", "ts"],
    "JavaScript": ["javascript", "js", "ecmascript", "es6"],
    "React": ["react", "reactjs", "react.js"],
    "Next.js": ["next.js", "nextjs"],
    "Vue.js": ["vue", "vuejs", "vue.js"],
    "Node.js": ["node.js", "nodejs", "node"],
    "Tailwind CSS": ["tailwind", "tailwindcss", "tailwind css"],
    "HTML/CSS": ["html", "css", "html5", "css3"],
    "Java": ["java"],
    "Spring Boot": ["spring", "spring boot", "springboot"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", ".net", "dotnet"],
    "Go": ["golang"],
    "Rust": ["rust"],
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres", "psql", "pgvector"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Docker": ["docker", "docker compose", "docker-compose", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Git": ["git", "github", "gitlab"],
    "CI/CD": ["ci/cd", "github actions", "gitlab ci", "jenkins"],
    "Linux": ["linux", "bash", "unix"],
    "AWS": ["aws", "amazon web services"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Azure": ["azure", "microsoft azure"],
    "REST APIs": ["rest", "rest api", "rest apis", "restful"],
    "GraphQL": ["graphql"],
    "PyTorch": ["pytorch"],
    "TensorFlow": ["tensorflow"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "Pandas": ["pandas"],
    "Pytest": ["pytest"],
    "Vitest": ["vitest"],
    "Jest": ["jest"],
    "Playwright": ["playwright"],
}

_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in SKILL_TAXONOMY.items():
    _ALIAS_TO_CANONICAL[_canonical.lower()] = _canonical
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL[_alias.lower()] = _canonical

_SKILL_PATTERNS: list[tuple[re.Pattern[str], str]] = []
for _alias, _canonical in sorted(
    _ALIAS_TO_CANONICAL.items(), key=lambda item: len(item[0]), reverse=True
):
    escaped = re.escape(_alias)
    pattern = re.compile(
        rf"(?<![A-Za-z0-9_.]){escaped}(?![A-Za-z0-9_+#])(?!\.[A-Za-z])",
        re.IGNORECASE,
    )
    _SKILL_PATTERNS.append((pattern, _canonical))

# Special-case "Go" only when capitalized to avoid matching the verb "go"
_GO_CASE_RE = re.compile(r"(?<![A-Za-z0-9_.])Go(?![A-Za-z0-9_+#])(?!\.[A-Za-z])")

_NICE_TO_HAVE_SPLIT_RE = re.compile(
    r"(?:nice to have|preferred|bonus|plus|good to have|desirable|optional)\s*[:\-]?",
    re.IGNORECASE,
)


def normalize_skill(raw: str) -> str:
    """Normalize a skill name or alias to its canonical taxonomy label."""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    return _ALIAS_TO_CANONICAL.get(cleaned.lower(), cleaned)


def normalize_skill_list(skills: list[str]) -> list[str]:
    """Normalize and deduplicate a list of skills preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in skills:
        canonical = normalize_skill(raw)
        key = canonical.lower()
        if canonical and key not in seen:
            seen.add(key)
            result.append(canonical)
    return result


def extract_skills_from_text(text: str) -> list[str]:
    """Extract canonical skills present in freeform text, ordered by first appearance."""
    if not text:
        return []

    first_hits: dict[str, tuple[int, str]] = {}

    for pattern, canonical in _SKILL_PATTERNS:
        key = canonical.lower()
        if key in first_hits:
            continue
        match = pattern.search(text)
        if match:
            first_hits[key] = (match.start(), canonical)

    if "go" not in first_hits:
        go_match = _GO_CASE_RE.search(text)
        if go_match:
            first_hits["go"] = (go_match.start(), "Go")

    return [canonical for _, canonical in sorted(first_hits.values(), key=lambda item: item[0])]


def extract_job_requirements_heuristic(title: str, description: str) -> tuple[list[str], list[str]]:
    """Split detected job skills into (required_skills, nice_to_have_skills)."""
    combined_title = f"{title}\n"
    match = _NICE_TO_HAVE_SPLIT_RE.search(description)
    if match:
        required_text = combined_title + description[: match.start()]
        nice_text = description[match.start() :]
        required = extract_skills_from_text(required_text)
        nice_raw = extract_skills_from_text(nice_text)
        req_keys = {skill.lower() for skill in required}
        nice = [skill for skill in nice_raw if skill.lower() not in req_keys]
        return required, nice

    return extract_skills_from_text(combined_title + description), []
