import hashlib
import re
from typing import Any

from app.services.ai.base import (
    TARGET_EMBEDDING_DIM,
    GapAnalysisOutput,
    JobRequirementsExtraction,
    normalize_embedding_768,
)
from app.services.matching.skill_taxonomy import extract_job_requirements_heuristic

_TOKEN_RE = re.compile(r"[a-z0-9+#.]{2,}", re.IGNORECASE)


class MockAIProvider:
    """Deterministic offline AI provider for CI, tests, and zero-key development."""

    provider_name = "mock"

    async def embed_text(self, text: str) -> list[float]:
        vec = [0.0] * TARGET_EMBEDDING_DIM
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % TARGET_EMBEDDING_DIM
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign

        return normalize_embedding_768(vec)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed_text(text) for text in texts]

    async def extract_job_requirements(
        self, title: str, description: str
    ) -> JobRequirementsExtraction:
        required, nice = extract_job_requirements_heuristic(title, description)
        return JobRequirementsExtraction(
            required_skills=required,
            nice_to_have_skills=nice,
        )

    async def generate_gap_analysis(
        self,
        *,
        job_title: str,
        company: str,
        fit_context: dict[str, Any],
        language: str = "en",
    ) -> GapAnalysisOutput:
        matched: list[str] = fit_context.get("matched_skills", [])
        missing_req: list[str] = fit_context.get("missing_required", [])
        missing_nice: list[str] = fit_context.get("missing_nice_to_have", [])
        warnings: list[str] = fit_context.get("fit_warnings", [])

        if language == "es":
            strengths = (
                [f"Cubres habilidades clave como {', '.join(matched[:4])}."]
                if matched
                else ["Tu perfil técnico es un buen punto de partida para este puesto."]
            )
            critical_gaps = [f"Falta requisito obligatorio: {s}." for s in missing_req]
            for warn in warnings:
                critical_gaps.append(warn)
            nice_gaps = [f"Deseable pendiente: {s}." for s in missing_nice]
            action_plan = []
            if missing_req:
                top_missing = ", ".join(missing_req[:3])
                action_plan.append(
                    f"Añade un proyecto breve o práctica demostrando {top_missing} en tu portfolio."
                )
            else:
                action_plan.append(
                    f"Destaca tus proyectos con {', '.join(matched[:3]) or 'tu stack principal'} "
                    f"al inicio de tu CV antes de aplicar a {company}."
                )
            summary = (
                f"Encaje para {job_title} en {company}: "
                f"{len(matched)} habilidades cubiertas, {len(missing_req)} brechas críticas."
            )
        else:
            strengths = (
                [f"You match core technologies including {', '.join(matched[:4])}."]
                if matched
                else ["Your technical background aligns with an entry-level track."]
            )
            critical_gaps = [f"Missing required skill: {s}." for s in missing_req]
            for warn in warnings:
                critical_gaps.append(warn)
            nice_gaps = [f"Missing nice-to-have: {s}." for s in missing_nice]
            action_plan = []
            if missing_req:
                top_missing = ", ".join(missing_req[:3])
                action_plan.append(
                    f"Build a focused mini-project or test suite showcasing {top_missing}."
                )
            else:
                action_plan.append(
                    f"Lead your resume with projects using "
                    f"{', '.join(matched[:3]) or 'your core stack'} when applying to {company}."
                )
            summary = (
                f"Match summary for {job_title} at {company}: "
                f"{len(matched)} matched skills, {len(missing_req)} critical gaps."
            )

        return GapAnalysisOutput(
            language=language,
            strengths=strengths,
            critical_gaps=critical_gaps,
            nice_to_have_gaps=nice_gaps,
            action_plan=action_plan,
            summary=summary,
        )
