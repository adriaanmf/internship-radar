import json

import httpx
import pytest

from app.services.ai.base import TARGET_EMBEDDING_DIM
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.mock_provider import MockAIProvider
from app.services.ai.ollama_provider import OllamaProvider
from app.services.matching.scorer import compute_hybrid_score
from app.services.matching.service import (
    _resolve_effective_provider,
    ensure_profile_embedding,
    profile_has_matching_input,
)
from app.services.matching.skill_taxonomy import (
    extract_job_requirements_heuristic,
    extract_skills_from_text,
    normalize_skill,
    normalize_skill_list,
)


def test_skill_taxonomy_normalization_and_extraction() -> None:
    assert normalize_skill("ts") == "TypeScript"
    assert normalize_skill("Postgres") == "PostgreSQL"
    assert normalize_skill("React.js") == "React"
    assert normalize_skill_list(["TS", "TypeScript", "postgres", "k8s"]) == [
        "TypeScript",
        "PostgreSQL",
        "Kubernetes",
    ]

    text = "Built main.py services using FastAPI, Docker Compose, and Go. Ready to go!"
    extracted = extract_skills_from_text(text)
    assert "FastAPI" in extracted
    assert "Docker" in extracted
    assert "Go" in extracted

    # Ensure filenames like main.py or index.ts alone don't falsely extract Python/TypeScript
    assert extract_skills_from_text("Check main.py and index.ts") == []


def test_job_requirements_heuristic_splits_required_and_nice() -> None:
    req, nice = extract_job_requirements_heuristic(
        "Backend Intern",
        "Required: Python, FastAPI, PostgreSQL.\nNice to have: Docker, Kubernetes.",
    )
    assert req == ["Python", "FastAPI", "PostgreSQL"]
    assert nice == ["Docker", "Kubernetes"]


def test_hybrid_score_formula_and_work_auth_warning() -> None:
    vec = [1.0] + [0.0] * (TARGET_EMBEDDING_DIM - 1)
    breakdown = compute_hybrid_score(
        candidate_skills=["Python", "FastAPI"],
        candidate_level="intern",
        candidate_regions=["EU"],
        candidate_work_auth=["EU"],
        candidate_languages=["English"],
        required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        nice_to_have_skills=["Kubernetes"],
        job_seniority="intern",
        job_region="NA",
        job_languages=["English"],
        requires_local_work_auth=True,
        cv_embedding=vec,
        job_embedding=vec,
    )
    # required: 2/4 = 50% (0.50*50 = 25)
    # nice: 0/1 = 0% (0.20*0 = 0)
    # semantic: 100% (0.20*100 = 20)
    # fit: 35 (seniority) + 0 (region mismatch) + 20 (language) + 0 (work auth) = 55 (0.10*55 = 5.5)
    # total = 25 + 0 + 20 + 5.5 = 50.5
    assert breakdown.total_score == pytest.approx(50.5, abs=0.1)
    assert breakdown.matched_skills == ["Python", "FastAPI"]
    assert breakdown.missing_required == ["PostgreSQL", "Docker"]
    assert breakdown.missing_nice_to_have == ["Kubernetes"]
    assert any("Work authorization alert" in w for w in breakdown.fit_warnings)


async def test_mock_ai_provider_produces_normalized_768_vectors() -> None:
    provider = MockAIProvider()
    v1 = await provider.embed_text("Python FastAPI PostgreSQL backend internship")
    v2 = await provider.embed_text("Python FastAPI Docker backend engineer")
    assert len(v1) == TARGET_EMBEDDING_DIM
    assert len(v2) == TARGET_EMBEDDING_DIM
    norm = sum(x * x for x in v1) ** 0.5
    assert norm == pytest.approx(1.0, rel=1e-4)

    gap_es = await provider.generate_gap_analysis(
        job_title="Backend Intern",
        company="EuroCloud",
        fit_context={"matched_skills": ["Python"], "missing_required": ["Docker"]},
        language="es",
    )
    assert gap_es.language == "es"
    assert any("Docker" in item for item in gap_es.critical_gaps)


async def test_gemini_and_ollama_providers_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "bad-model" in url:
            return httpx.Response(404, json={"error": "model not found"})
        if "overloaded-model" in url:
            return httpx.Response(503, json={"error": "model overloaded"})
        if "generativelanguage.googleapis.com" in url and "batchEmbedContents" in url:
            body = json.loads(request.content.decode("utf-8"))
            reqs = body["requests"]
            assert reqs[0]["outputDimensionality"] == 768
            return httpx.Response(
                200,
                json={"embeddings": [{"values": [0.5] * 768} for _ in reqs]},
            )
        if "generativelanguage.googleapis.com" in url and "embedContent" in url:
            body = json.loads(request.content.decode("utf-8"))
            assert body["output_dimensionality"] == 768
            assert request.headers["x-goog-api-key"] == "test-key"
            return httpx.Response(200, json={"embedding": {"values": [0.5] * 768}})
        if "generativelanguage.googleapis.com" in url and "generateContent" in url:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "strengths": ["Strong Python"],
                                                "critical_gaps": ["Needs Docker"],
                                                "nice_to_have_gaps": [],
                                                "action_plan": ["Containerize API"],
                                                "summary": "Good fit.",
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        if "localhost:11434/api/embeddings" in url:
            return httpx.Response(200, json={"embedding": [0.25] * 768})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gemini = GeminiProvider(api_key="test-key", http_client=client)
        g_vec = await gemini.embed_text("Python developer")
        assert len(g_vec) == 768
        assert gemini.last_embed_used_fallback is False
        assert _resolve_effective_provider(gemini, fallback_attr="last_embed_used_fallback") == (
            "gemini"
        )
        g_batch = await gemini.embed_batch(["Python developer", "React developer"])
        assert len(g_batch) == 2
        assert len(g_batch[0]) == 768
        assert gemini.last_embed_used_fallback is False
        g_gap = await gemini.generate_gap_analysis(
            job_title="Backend Intern",
            company="TestCo",
            fit_context={"matched_skills": ["Python"]},
        )
        assert g_gap.strengths == ["Strong Python"]
        assert gemini.last_gap_used_fallback is False
        assert _resolve_effective_provider(gemini, fallback_attr="last_gap_used_fallback") == (
            "gemini"
        )

        failing_gemini = GeminiProvider(
            api_key="test-key", http_client=client, embed_model="bad-model"
        )
        http_err_vec = await failing_gemini.embed_text("Python developer")
        assert len(http_err_vec) == 768
        assert failing_gemini.last_embed_used_fallback is True

        retry_gemini = GeminiProvider(
            api_key="test-key", http_client=client, chat_model="overloaded-model"
        )
        retried_gap = await retry_gemini.generate_gap_analysis(
            job_title="Backend Intern",
            company="TestCo",
            fit_context={"matched_skills": ["Python"]},
        )
        assert retried_gap.strengths == ["Strong Python"]
        assert retry_gemini.last_gap_used_fallback is False

        no_key_gemini = GeminiProvider(api_key="", http_client=client)
        fallback_vec = await no_key_gemini.embed_text("Python developer")
        assert len(fallback_vec) == 768
        assert no_key_gemini.last_embed_used_fallback is True
        assert (
            _resolve_effective_provider(no_key_gemini, fallback_attr="last_embed_used_fallback")
            == "mock"
        )
        fallback_gap = await no_key_gemini.generate_gap_analysis(
            job_title="Backend Intern",
            company="TestCo",
            fit_context={"matched_skills": ["Python"]},
        )
        assert no_key_gemini.last_gap_used_fallback is True
        assert fallback_gap.summary

        ollama = OllamaProvider(base_url="http://localhost:11434", http_client=client)
        o_vec = await ollama.embed_text("Python developer")
        assert len(o_vec) == 768
        assert ollama.last_embed_used_fallback is False


async def test_ensure_profile_embedding_skips_loop_reembed_after_fallback() -> None:
    from types import SimpleNamespace

    calls = 0

    class _FallbackProvider:
        provider_name = "gemini"
        last_embed_used_fallback = True

        async def embed_text(self, _text: str) -> list[float]:
            nonlocal calls
            calls += 1
            return [0.1] * 768

        async def extract_job_requirements(self, _t: str, _d: str):
            raise NotImplementedError

        async def generate_gap_analysis(self, **_kwargs):
            raise NotImplementedError

    user = SimpleNamespace(full_name="Test User")
    profile = SimpleNamespace(
        skills=["Python"],
        experience_level="intern",
        target_roles=["Backend Intern"],
        target_regions=["EU"],
        work_authorizations=["EU"],
        spoken_languages=["English"],
        sanitized_cv_text="Python FastAPI",
        cv_embedding=None,
        cv_version_hash=None,
        embedding_provider=None,
    )
    provider = _FallbackProvider()

    assert await ensure_profile_embedding(profile, user, provider) is True
    assert calls == 1
    assert profile.embedding_provider == "mock"

    # Inside list_jobs / recompute loops with allow_reembed=False, fallback must not retry per job
    assert await ensure_profile_embedding(profile, user, provider, allow_reembed=False) is False
    assert calls == 1


async def test_empty_profile_returns_zero_score_and_skips_embedding() -> None:
    from types import SimpleNamespace

    calls = 0

    class _CountingProvider:
        provider_name = "gemini"
        last_embed_used_fallback = False

        async def embed_text(self, _text: str) -> list[float]:
            nonlocal calls
            calls += 1
            return [0.2] * 768

        async def extract_job_requirements(self, _t: str, _d: str):
            raise NotImplementedError

        async def generate_gap_analysis(self, **_kwargs):
            raise NotImplementedError

    breakdown = compute_hybrid_score(
        candidate_skills=[],
        candidate_level="intern",
        candidate_regions=[],
        candidate_work_auth=[],
        candidate_languages=[],
        required_skills=["Python"],
        nice_to_have_skills=[],
        job_seniority="intern",
        job_region="EU",
        job_languages=[],
        requires_local_work_auth=False,
        cv_embedding=None,
        job_embedding=[0.2] * 768,
    )
    assert breakdown.total_score == 0.0
    assert breakdown.skill_score == 0.0
    assert breakdown.semantic_score == 0.0

    user = SimpleNamespace(full_name="Empty User")
    empty_profile = SimpleNamespace(
        skills=[],
        experience_level="intern",
        target_roles=[],
        target_regions=[],
        work_authorizations=[],
        spoken_languages=[],
        sanitized_cv_text=None,
        cv_embedding=[0.1] * 768,
        cv_version_hash="old-hash",
        embedding_provider="gemini",
    )
    assert profile_has_matching_input(empty_profile) is False
    changed = await ensure_profile_embedding(empty_profile, user, _CountingProvider())
    assert changed is True
    assert calls == 0
    assert empty_profile.cv_embedding is None
    assert empty_profile.embedding_provider is None
