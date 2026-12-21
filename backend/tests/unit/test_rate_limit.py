import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.main import create_app


def test_sliding_window_rate_limiter_enforces_limit() -> None:
    limiter = SlidingWindowRateLimiter()
    for _ in range(3):
        allowed, retry = limiter.is_allowed("auth:1.2.3.4", limit=3, window_seconds=60)
        assert allowed is True
        assert retry == 0

    blocked, retry_after = limiter.is_allowed("auth:1.2.3.4", limit=3, window_seconds=60)
    assert blocked is False
    assert retry_after >= 1

    # Different IP remains independent
    other_allowed, _ = limiter.is_allowed("auth:5.6.7.8", limit=3, window_seconds=60)
    assert other_allowed is True


async def test_security_headers_and_ingest_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    get_settings.cache_clear()
    rate_limiter.reset()

    try:
        test_app = create_app()
        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.headers["x-content-type-options"] == "nosniff"
            assert health.headers["x-frame-options"] == "DENY"
            assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"

            # Ingest rule allows 10 POST requests/min per IP, 11th returns 429
            for _ in range(10):
                resp = await client.post("/api/v1/ingest/run")
                assert resp.status_code == 403

            limited = await client.post(
                "/api/v1/ingest/run",
                headers={"Origin": "http://localhost:5173"},
            )
            assert limited.status_code == 429
            assert "retry-after" in limited.headers
            assert limited.headers["access-control-allow-origin"] == "http://localhost:5173"
            assert limited.json()["error"]["code"] == "rate_limit_exceeded"
    finally:
        rate_limiter.reset()
        monkeypatch.delenv("RATE_LIMIT_ENABLED", raising=False)
        get_settings.cache_clear()
