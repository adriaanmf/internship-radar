import json
import logging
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
_FALLBACK_CHAT_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
logger = logging.getLogger(__name__)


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
        self.last_embed_used_fallback = False
        self.last_gap_used_fallback = False

    async def embed_text(self, text: str) -> list[float]:
        if not self._api_key:
            logger.warning("Gemini API key is missing; falling back to mock embeddings.")
            self.last_embed_used_fallback = True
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
                self.last_embed_used_fallback = False
                return normalize_embedding_768([float(v) for v in values])
            logger.warning("Gemini embedContent returned empty vector; falling back to mock.")
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Gemini embedContent failed with HTTP %s for model %s; falling back to mock.",
                exc.response.status_code,
                self._embed_model,
            )
        except Exception as exc:
            logger.warning(
                "Gemini embedContent failed (%s); falling back to mock.",
                type(exc).__name__,
            )
        finally:
            if owns_client:
                await client.aclose()

        self.last_embed_used_fallback = True
        return await self._fallback.embed_text(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self._api_key:
            logger.warning("Gemini API key is missing; falling back to mock batch embeddings.")
            self.last_embed_used_fallback = True
            return [await self._fallback.embed_text(t) for t in texts]

        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=30.0)
        url = f"{GEMINI_API_BASE}/models/{self._embed_model}:batchEmbedContents"
        results: list[list[float]] = []
        used_fallback = False

        try:
            for start in range(0, len(texts), 20):
                chunk = texts[start : start + 20]
                payload = {
                    "requests": [
                        {
                            "model": f"models/{self._embed_model}",
                            "content": {"parts": [{"text": text[:1500]}]},
                            "outputDimensionality": TARGET_EMBEDDING_DIM,
                        }
                        for text in chunk
                    ]
                }
                try:
                    response = await client.post(
                        url,
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": self._api_key,
                        },
                        json=payload,
                    )
                    response.raise_for_status()
                    embeddings = response.json().get("embeddings", [])
                    if len(embeddings) != len(chunk):
                        raise ValueError("Mismatched embedding count from Gemini batch API")
                    for item in embeddings:
                        values = item.get("values") if isinstance(item, dict) else None
                        if not isinstance(values, list) or not values:
                            raise ValueError("Missing vector values in Gemini batch API response")
                        results.append(normalize_embedding_768([float(v) for v in values]))
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    logger.warning(
                        "Gemini batchEmbedContents failed with HTTP %s for model %s; "
                        "falling back to mock.",
                        status_code,
                        self._embed_model,
                    )
                    used_fallback = True
                    for text in texts[start:]:
                        results.append(await self._fallback.embed_text(text))
                    break
                except Exception as exc:
                    logger.warning(
                        "Gemini batchEmbedContents failed (%s); falling back to mock.",
                        type(exc).__name__,
                    )
                    used_fallback = True
                    for text in texts[start:]:
                        results.append(await self._fallback.embed_text(text))
                    break
        finally:
            if owns_client:
                await client.aclose()

        self.last_embed_used_fallback = used_fallback
        return results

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
            logger.warning("Gemini API key is missing; falling back to mock gap analysis.")
            self.last_gap_used_fallback = True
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
                parsed = GapAnalysisOutput.model_validate_json(raw)
                self.last_gap_used_fallback = False
                return parsed
            except Exception as exc:
                logger.warning(
                    "Gemini gap analysis JSON parse failed (%s); falling back to mock.",
                    type(exc).__name__,
                )
        self.last_gap_used_fallback = True
        return await self._fallback.generate_gap_analysis(
            job_title=job_title,
            company=company,
            fit_context=fit_context,
            language=language,
        )

    async def _generate_structured_json(self, prompt: str, schema: dict[str, Any]) -> str | None:
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=30.0)
        models_to_try = list(dict.fromkeys([self._chat_model, *_FALLBACK_CHAT_MODELS]))
        try:
            for model in models_to_try:
                url = f"{GEMINI_API_BASE}/models/{model}:generateContent"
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
                        continue
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts:
                        return str(parts[0].get("text"))
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    logger.warning(
                        "Gemini generateContent failed with HTTP %s for model %s.",
                        status_code,
                        model,
                    )
                    if status_code not in {404, 429, 500, 503, 504}:
                        return None
                except Exception as exc:
                    logger.warning(
                        "Gemini generateContent failed (%s) for model %s.",
                        type(exc).__name__,
                        model,
                    )
                    return None
        finally:
            if owns_client:
                await client.aclose()
        return None
