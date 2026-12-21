import hashlib
import json
import math
from dataclasses import dataclass, field

from app.services.matching.skill_taxonomy import normalize_skill_list


@dataclass(slots=True)
class ScoreBreakdown:
    total_score: float
    skill_score: float
    required_score: float
    nice_to_have_score: float
    semantic_score: float
    fit_score: float
    matched_skills: list[str]
    missing_required: list[str]
    missing_nice_to_have: list[str]
    fit_warnings: list[str] = field(default_factory=list)


def cosine_similarity(vec_a: list[float] | None, vec_b: list[float] | None) -> float:
    """Compute cosine similarity between two equal-length vectors in [-1.0, 1.0]."""
    if vec_a is None or vec_b is None or len(vec_a) == 0 or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def compute_cv_version_hash(
    *,
    skills: list[str],
    experience_level: str,
    target_regions: list[str],
    work_authorizations: list[str],
    spoken_languages: list[str],
    sanitized_cv_text: str | None,
) -> str:
    """Compute a deterministic cache key representing the candidate's current profile state."""
    payload = {
        "skills": sorted(s.lower() for s in normalize_skill_list(skills)),
        "experience_level": experience_level.strip().lower(),
        "target_regions": sorted(r.upper() for r in target_regions),
        "work_authorizations": sorted(w.upper() for w in work_authorizations),
        "spoken_languages": sorted(lang.lower() for lang in spoken_languages),
        "sanitized_cv_text": (sanitized_cv_text or "").strip(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_hybrid_score(
    *,
    candidate_skills: list[str],
    candidate_level: str,
    candidate_regions: list[str],
    candidate_work_auth: list[str],
    candidate_languages: list[str],
    required_skills: list[str],
    nice_to_have_skills: list[str],
    job_seniority: str,
    job_region: str,
    job_languages: list[str],
    requires_local_work_auth: bool,
    cv_embedding: list[float] | None,
    job_embedding: list[float] | None,
) -> ScoreBreakdown:
    """Compute transparent 0-100 score: 0.50*req + 0.20*nice + 0.20*semantic + 0.10*fit."""
    norm_candidate = normalize_skill_list(candidate_skills)
    cand_set = {s.lower() for s in norm_candidate}

    norm_req = normalize_skill_list(required_skills)
    norm_nice = normalize_skill_list(nice_to_have_skills)

    matched_req = [s for s in norm_req if s.lower() in cand_set]
    missing_req = [s for s in norm_req if s.lower() not in cand_set]
    matched_nice = [s for s in norm_nice if s.lower() in cand_set]
    missing_nice = [s for s in norm_nice if s.lower() not in cand_set]

    matched_all = normalize_skill_list([*matched_req, *matched_nice])

    if not norm_candidate and cv_embedding is None:
        return ScoreBreakdown(
            total_score=0.0,
            skill_score=0.0,
            required_score=0.0,
            nice_to_have_score=0.0,
            semantic_score=0.0,
            fit_score=0.0,
            matched_skills=[],
            missing_required=missing_req,
            missing_nice_to_have=missing_nice,
            fit_warnings=[],
        )

    req_score = (len(matched_req) / len(norm_req) * 100.0) if norm_req else 50.0
    nice_score = (len(matched_nice) / len(norm_nice) * 100.0) if norm_nice else 100.0
    skill_score = round((0.714 * req_score + 0.286 * nice_score), 1)

    cos_sim = cosine_similarity(cv_embedding, job_embedding)
    semantic_score = round(max(0.0, min(100.0, cos_sim * 100.0)), 1)

    fit_points = 0.0
    warnings: list[str] = []

    # 1. Seniority fit (35 pts)
    if candidate_level.lower() == job_seniority.lower() or (
        candidate_level.lower() == "intern" and job_seniority.lower() in {"intern", "coop"}
    ):
        fit_points += 35.0
    else:
        fit_points += 15.0

    # 2. Region fit (25 pts)
    cand_regions_upper = {r.upper() for r in candidate_regions}
    if (
        not cand_regions_upper
        or job_region.upper() == "REMOTE"
        or job_region.upper() in cand_regions_upper
    ):
        fit_points += 25.0
    else:
        warnings.append(f"Region mismatch: role is in {job_region}.")

    # 3. Language fit (20 pts)
    cand_langs = {lang.lower() for lang in candidate_languages}
    missing_langs = [lang for lang in job_languages if lang.lower() not in cand_langs]
    if not job_languages or not missing_langs:
        fit_points += 20.0
    else:
        fit_points += max(0.0, 20.0 * (1 - len(missing_langs) / len(job_languages)))
        warnings.append(f"Language requirement: {', '.join(missing_langs)}.")

    # 4. Work authorization fit (20 pts)
    cand_auth_upper = {a.upper() for a in candidate_work_auth}
    if not requires_local_work_auth or job_region.upper() in cand_auth_upper:
        fit_points += 20.0
    else:
        warnings.append(
            f"Work authorization alert: role in {job_region} "
            "requires local permit / no sponsorship."
        )

    total = round(
        0.50 * req_score + 0.20 * nice_score + 0.20 * semantic_score + 0.10 * fit_points,
        1,
    )

    return ScoreBreakdown(
        total_score=total,
        skill_score=skill_score,
        required_score=round(req_score, 1),
        nice_to_have_score=round(nice_score, 1),
        semantic_score=semantic_score,
        fit_score=round(fit_points, 1),
        matched_skills=matched_all,
        missing_required=missing_req,
        missing_nice_to_have=missing_nice,
        fit_warnings=warnings,
    )
