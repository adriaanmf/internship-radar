import asyncio
import json
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.ai.base import (
    GapAnalysisOutput,
    JobRequirementsExtraction,
    normalize_embedding_768,
)
from app.services.ai.mock_provider import MockAIProvider
from app.services.matching.skill_taxonomy import normalize_skill_list


class OllamaProvider:
    """Local-first Ollama provider (100% private on-device inference)."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        chat_model: str | None = None,
        embed_model: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self._base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._chat_model = chat_model or settings.ollama_chat_model
        self._embed_model = embed_model or settings.ollama_embed_model
        self._http_client = http_client
        self._fallback = MockAIProvider()
        self.last_embed_used_fallback = False
        self.last_gap_used_fallback = False

    async def embed_text(self, text: str) -> list[float]:
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=30.0)
        try:
            response = await client.post(
                f"{self._base_url}/api/embeddings",
                json={"model": self._embed_model, "prompt": text[:4000]},
            )
            response.raise_for_status()
            vector = response.json().get("embedding")
            if isinstance(vector, list) and vector:
                self.last_embed_used_fallback = False
                return normalize_embedding_768([float(v) for v in vector])
        except Exception:
            self.last_embed_used_fallback = True
            return await self._fallback.embed_text(text)
        finally:
            if owns_client:
                await client.aclose()

        self.last_embed_used_fallback = True
        return await self._fallback.embed_text(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        sem = asyncio.Semaphore(4)

        async def _embed_one(text: str) -> list[float]:
            async with sem:
                return await self.embed_text(text)

        return list(await asyncio.gather(*(_embed_one(t) for t in texts)))

    async def extract_job_requirements(
        self, title: str, description: str
    ) -> JobRequirementsExtraction:
        prompt = (
            "Extract technical skills from this internship/junior job posting. "
            'Return strictly JSON: {"required_skills": [...], "nice_to_have_skills": [...]}.\n'
            f"Title: {title}\nDescription:\n{description[:3000]}"
        )
        raw_json = await self._chat_json(prompt)
        if raw_json:
            try:
                parsed = JobRequirementsExtraction.model_validate_json(raw_json)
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
        lang_instruction = "Spanish" if language == "es" else "English"
        prompt = (
            f"You are a concise career mentor. Respond in {lang_instruction}. "
            "Given ONLY this anonymized skill diff JSON, return strictly JSON with keys: "
            '{"strengths": [str], "critical_gaps": [str], '
            '"nice_to_have_gaps": [str], "action_plan": [str], "summary": str}.\n'
            f"Role: {job_title} at {company}\n"
            f"Context: {json.dumps(fit_context)}"
        )
        raw_json = await self._chat_json(prompt)
        if raw_json:
            try:
                parsed = GapAnalysisOutput.model_validate_json(raw_json)
                self.last_gap_used_fallback = False
                return parsed
            except Exception:
                pass
        self.last_gap_used_fallback = True
        return await self._fallback.generate_gap_analysis(
            job_title=job_title,
            company=company,
            fit_context=fit_context,
            language=language,
        )

    async def _chat_json(self, prompt: str) -> str | None:
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=45.0)
        try:
            response = await client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._chat_model,
                    "format": "json",
                    "stream": False,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            content = response.json().get("message", {}).get("content")
            return str(content) if content else None
        except Exception:
            return None
        finally:
            if owns_client:
                await client.aclose()
