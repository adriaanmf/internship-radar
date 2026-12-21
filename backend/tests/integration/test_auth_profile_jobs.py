from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.hashing import compute_job_dedup_hash
from app.core.security import create_refresh_token
from app.models.job import JobOffer


async def _register_and_get_headers(
    client: AsyncClient, email: str, full_name: str
) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": full_name},
    )
    assert response.status_code == 201
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_readiness_endpoint_reports_pgvector_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "pgvector": "ok"}


async def test_auth_register_login_refresh_me_and_demo(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice@Example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Doe",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["user"]["email"] == "alice@example.com"
    assert reg_data["token_type"] == "bearer"

    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Doe",
        },
    )
    assert dup.status_code == 409

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Refresh token must not work as access token
    wrong_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert wrong_me.status_code == 401

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    demo = await client.post("/api/v1/auth/demo")
    assert demo.status_code == 200
    assert demo.json()["user"]["is_demo"] is True


async def test_profile_is_isolated_per_user(client: AsyncClient) -> None:
    headers_a = await _register_and_get_headers(client, "usera@example.com", "User A")
    headers_b = await _register_and_get_headers(client, "userb@example.com", "User B")

    update_a = await client.put(
        "/api/v1/profile",
        headers=headers_a,
        json={
            "skills": ["Python", "FastAPI", "PostgreSQL"],
            "target_regions": ["EU"],
            "spoken_languages": ["English", "Spanish"],
            "experience_level": "intern",
        },
    )
    assert update_a.status_code == 200
    assert update_a.json()["skills"] == ["Python", "FastAPI", "PostgreSQL"]

    update_b = await client.put(
        "/api/v1/profile",
        headers=headers_b,
        json={"skills": ["Java", "Spring"], "target_regions": ["NA"]},
    )
    assert update_b.status_code == 200

    profile_a = await client.get("/api/v1/profile", headers=headers_a)
    profile_b = await client.get("/api/v1/profile", headers=headers_b)
    assert profile_a.json()["skills"] == ["Python", "FastAPI", "PostgreSQL"]
    assert profile_b.json()["skills"] == ["Java", "Spring Boot"]


async def test_jobs_crud_filters_and_user_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    headers_a = await _register_and_get_headers(client, "ownera@example.com", "Owner A")
    headers_b = await _register_and_get_headers(client, "ownerb@example.com", "Owner B")

    # Seed one public ingested job
    public_job = JobOffer(
        created_by_user_id=None,
        source="arbeitnow",
        external_id="pub-1",
        dedup_hash=compute_job_dedup_hash(
            source="arbeitnow",
            title="Backend Intern",
            company="EuroTech",
            external_id="pub-1",
        ),
        url="https://eurotech.example/jobs/1",
        title="Backend Intern",
        company="EuroTech",
        location="Berlin, Germany",
        region="EU",
        country_code="DE",
        modality="hybrid",
        seniority="intern",
        languages_required=["English"],
        requires_local_work_auth=False,
        description_raw="Python and FastAPI internship in Berlin.",
        deadline_at=datetime.now(UTC) + timedelta(days=10),
    )
    db_session.add(public_job)
    await db_session.commit()
    await db_session.refresh(public_job)

    # User A creates a private manual job
    create_resp = await client.post(
        "/api/v1/jobs",
        headers=headers_a,
        json={
            "title": "Software Engineer Intern",
            "company": "MapleCloud",
            "location": "Toronto, Canada",
            "region": "NA",
            "country_code": "CA",
            "modality": "remote",
            "seniority": "intern",
            "requires_local_work_auth": True,
            "description_raw": "Python, Docker, Kubernetes",
        },
    )
    assert create_resp.status_code == 201
    private_job_id = create_resp.json()["id"]

    # User A sees both public and own manual job, without fake matches before filling profile
    list_a = await client.get("/api/v1/jobs", headers=headers_a)
    assert list_a.status_code == 200
    assert list_a.json()["total"] == 2
    assert list_a.json()["items"][0]["match"] is None

    empty_filtered = await client.get("/api/v1/jobs?min_score=10", headers=headers_a)
    assert empty_filtered.status_code == 200
    assert empty_filtered.json()["total"] == 0

    # Filters work
    eu_only = await client.get(
        "/api/v1/jobs?region=EU&country=DE&has_deadline=true",
        headers=headers_a,
    )
    assert eu_only.status_code == 200
    assert eu_only.json()["total"] == 1
    assert eu_only.json()["items"][0]["company"] == "EuroTech"

    # User B only sees public job, not User A's manual job
    list_b = await client.get("/api/v1/jobs", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 1

    # User B cannot access, update, or delete User A's manual job
    get_other = await client.get(f"/api/v1/jobs/{private_job_id}", headers=headers_b)
    assert get_other.status_code == 404
    patch_other = await client.patch(
        f"/api/v1/jobs/{private_job_id}",
        headers=headers_b,
        json={"title": "Hacked"},
    )
    assert patch_other.status_code == 404
    del_other = await client.delete(f"/api/v1/jobs/{private_job_id}", headers=headers_b)
    assert del_other.status_code == 404

    # User A can update and delete own manual job
    patch_a = await client.patch(
        f"/api/v1/jobs/{private_job_id}",
        headers=headers_a,
        json={"modality": "hybrid"},
    )
    assert patch_a.status_code == 200
    assert patch_a.json()["modality"] == "hybrid"

    del_a = await client.delete(f"/api/v1/jobs/{private_job_id}", headers=headers_a)
    assert del_a.status_code == 204


async def test_email_verification_flow_and_attempt_limits(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_codes: list[str] = []

    async def fake_send_email(**kwargs: object) -> None:
        captured_codes.append(str(kwargs["code"]))

    monkeypatch.setenv("EMAIL_VERIFICATION_ENABLED", "true")
    monkeypatch.setenv("EMAIL_PROVIDER", "console")
    monkeypatch.setattr("app.api.v1.endpoints.auth.send_verification_email", fake_send_email)
    get_settings.cache_clear()

    try:
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "verify.me@example.com",
                "password": "StrongPassword123!",
                "full_name": "Verify User",
                "language": "es",
            },
        )
        assert reg.status_code == 201
        reg_json = reg.json()
        assert reg_json["verification_required"] is True
        assert reg_json["access_token"] is None
        assert len(captured_codes) == 1

        blocked_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "verify.me@example.com", "password": "StrongPassword123!"},
        )
        assert blocked_login.status_code == 403

        stale_refresh = create_refresh_token(reg_json["user"]["id"])
        blocked_refresh = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": stale_refresh},
        )
        assert blocked_refresh.status_code == 403

        wrong = await client.post(
            "/api/v1/auth/verify-email",
            json={"email": "verify.me@example.com", "code": "000000"},
        )
        assert wrong.status_code == 400

        resend = await client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "verify.me@example.com", "language": "en"},
        )
        assert resend.status_code == 200
        assert len(captured_codes) == 2

        verified = await client.post(
            "/api/v1/auth/verify-email",
            json={"email": "verify.me@example.com", "code": captured_codes[-1]},
        )
        assert verified.status_code == 200
        token = verified.json()["access_token"]
        assert token
        assert verified.json()["user"]["is_email_verified"] is True

        ok_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "verify.me@example.com", "password": "StrongPassword123!"},
        )
        assert ok_login.status_code == 200
    finally:
        get_settings.cache_clear()
