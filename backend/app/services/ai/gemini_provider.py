import json
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.ai.base import (
    TARGET_EMBEDDING_DIM,
    GapAnalysisOutput,
    JobRequirementsExtraction,
    normalize_embedding_768,
)
from app.services.ai.mock_provider import MockAIProvider
from app.services.matching.skill_taxonomy import normalize_skill_list

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    """Gemini API provider using 768d MRL embeddings and structured JSON outputs."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        chat_model: str | None = None,
        embed_model: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._chat_model = chat_model or settings.gemini_chat_model
        self._embed_model = embed_model or settings.gemini_embed_model
        self._http_client = http_client
        self._fallback = MockAIProvider()

    async def embed_text(self, text: str) -> list[float]:
        if not self._api_key:
            return await self._fallback.embed_text(text)

        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=20.0)
        url = f"{GEMINI_API_BASE}/models/{self._embed_model}:embedContent"
        try:
            response = await client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                },
                json={
                    "content": {"parts": [{"text": text[:6000]}]},
                    "output_dimensionality": TARGET_EMBEDDING_DIM,
                },
            )
            response.raise_for_status()
            values = response.json().get("embedding", {}).get("values")
            if isinstance(values, list) and values:
                return normalize_embedding_768([float(v) for v in values])
        except Exception:
            return await self._fallback.embed_text(text)
        finally:
            if owns_client:
                await client.aclose()

        return await self._fallback.embed_text(text)

    async def extract_job_requirements(
        self, title: str, description: str
    ) -> JobRequirementsExtraction:
        if not self._api_key:
            return await self._fallback.extract_job_requirements(title, description)

        prompt = (
            "Extract technical skills from this entry-level/internship posting. "
            'Return JSON with "required_skills" and "nice_to_have_skills" arrays.\n'
            f"Title: {title}\nDescription:\n{description[:4000]}"
        )
        schema = {
            "type": "OBJECT",
            "properties": {
                "required_skills": {"type": "ARRAY", "items": {"type": "STRING"}},
                "nice_to_have_skills": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
            "required": ["required_skills", "nice_to_have_skills"],
        }
        raw = await self._generate_structured_json(prompt, schema)
        if raw:
            try:
                parsed = JobRequirementsExtraction.model_validate_json(raw)
                return JobRequirementsExtraction(
                    required_skills=normalize_skill_list(parsed.required_skills),
                    nice_to_have_skills=normalize_skill_list(parsed.nice_to_have_skills),
                )
            except Exception:
                pass
        return await self._fallback.extract_job_requirements(title, description)

    async def generate_gap_analysis(
        self,
        *,
        job_title: str,
        company: str,
        fit_context: dict[str, Any],
        language: str = "en",
    ) -> GapAnalysisOutput:
        if not self._api_key:
            return await self._fallback.generate_gap_analysis(
                job_title=job_title,
                company=company,
                fit_context=fit_context,
                language=language,
            )

        lang_instruction = "Spanish" if language == "es" else "English"
        prompt = (
            f"You are a career coach. Write strictly in {lang_instruction}. "
            "Analyze this anonymized skill diff (no PII) and return concise, realistic feedback.\n"
            f"Role: {job_title} at {company}\n"
            f"Context: {json.dumps(fit_context)}"
        )
        schema = {
            "type": "OBJECT",
            "properties": {
                "strengths": {"type": "ARRAY", "items": {"type": "STRING"}},
                "critical_gaps": {"type": "ARRAY", "items": {"type": "STRING"}},
                "nice_to_have_gaps": {"type": "ARRAY", "items": {"type": "STRING"}},
                "action_plan": {"type": "ARRAY", "items": {"type": "STRING"}},
                "summary": {"type": "STRING"},
            },
            "required": [
                "strengths",
                "critical_gaps",
                "nice_to_have_gaps",
                "action_plan",
                "summary",
            ],
        }
        raw = await self._generate_structured_json(prompt, schema)
        if raw:
            try:
                return GapAnalysisOutput.model_validate_json(raw)
            except Exception:
                pass
        return await self._fallback.generate_gap_analysis(
            job_title=job_title,
            company=company,
            fit_context=fit_context,
            language=language,
        )

    async def _generate_structured_json(self, prompt: str, schema: dict[str, Any]) -> str | None:
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=30.0)
        url = f"{GEMINI_API_BASE}/models/{self._chat_model}:generateContent"
        try:
            response = await client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                },
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "responseSchema": schema,
                        "temperature": 0.2,
                    },
                },
            )
            response.raise_for_status()
            candidates = response.json().get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            return str(parts[0].get("text")) if parts else None
        except Exception:
            return None
        finally:
            if owns_client:
                await client.aclose()
