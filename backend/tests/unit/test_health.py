from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_health_check_returns_ok() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Internship Radar API"
    assert "version" in payload
    assert "ai_provider" in payload
