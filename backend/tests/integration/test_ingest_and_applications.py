from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.api.v1.endpoints import ingest as ingest_endpoint
from app.core.config import get_settings
from app.services.ingestion.base import NormalizedJobData


class _FakeAdapter:
    name = "fake_eu"

    async def fetch_jobs(self) -> list[NormalizedJobData]:
        return [
            NormalizedJobData(
                source="fake_eu",
                external_id="job-100",
                url="https://example.eu/jobs/100",
                title="Python Backend Intern",
                company="EuroCloud",
                location="Amsterdam, Netherlands",
                region="EU",
                country_code="NL",
                modality="hybrid",
                seniority="intern",
                languages_required=["English"],
                requires_local_work_auth=False,
                description_raw="Build REST APIs with FastAPI and PostgreSQL.",
                deadline_at=datetime.now(UTC) + timedelta(days=14),
            ),
            NormalizedJobData(
                source="fake_eu",
                external_id="job-100",  # intentional intra-batch duplicate
                url="https://example.eu/jobs/100",
                title="Python Backend Intern",
                company="EuroCloud",
            ),
        ]


async def _register_user(client: AsyncClient, email: str, full_name: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": full_name},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_ingest_run_requires_token_and_deduplicates(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    forbidden = await client.post("/api/v1/ingest/run")
    assert forbidden.status_code == 403

    monkeypatch.setattr(ingest_endpoint, "build_adapters", lambda _payload: [_FakeAdapter()])
    settings = get_settings()
    headers = {"X-Ingest-Token": settings.ingest_cron_token}

    first = await client.post("/api/v1/ingest/run", headers=headers)
    assert first.status_code == 200
    assert first.json()["fetched"] == 2
    assert first.json()["inserted"] == 1
    assert first.json()["skipped_duplicates"] == 1

    # Running again must skip all duplicates against DB
    second = await client.post("/api/v1/ingest/run", headers=headers)
    assert second.status_code == 200
    assert second.json()["inserted"] == 0
    assert second.json()["skipped_duplicates"] == 2


async def test_import_job_and_application_kanban_tracker_lifecycle(client: AsyncClient) -> None:
    headers_a = await _register_user(client, "trackera@example.com", "Tracker A")
    headers_b = await _register_user(client, "trackerb@example.com", "Tracker B")

    imported = await client.post(
        "/api/v1/jobs/import",
        headers=headers_a,
        json={
            "company": "NordicAI",
            "location": "Berlin, Germany",
            "raw_text": (
                "Backend Engineering Intern\n"
                "Looking for Python, FastAPI, Docker. Fluent English required.\n"
                "Apply by: 2027-04-01\n"
                "No visa sponsorship available."
            ),
        },
    )
    assert imported.status_code == 201
    job_data = imported.json()
    assert job_data["source"] == "manual_import"
    assert job_data["region"] == "EU"
    assert job_data["country_code"] == "DE"
    assert job_data["seniority"] == "intern"
    assert job_data["requires_local_work_auth"] is True
    assert job_data["deadline_at"] is not None

    # Create application in Kanban
    created_app = await client.post(
        "/api/v1/applications",
        headers=headers_a,
        json={
            "job_id": job_data["id"],
            "status": "saved",
            "priority": 1,
            "notes": "Need to review FastAPI async patterns.",
        },
    )
    assert created_app.status_code == 201
    app_data = created_app.json()
    app_id = app_data["id"]
    assert len(app_data["events"]) == 1
    assert app_data["events"][0]["event_type"] == "created"
    assert app_data["applied_at"] is None

    # Duplicate application for same job rejected
    dup_app = await client.post(
        "/api/v1/applications",
        headers=headers_a,
        json={"job_id": job_data["id"]},
    )
    assert dup_app.status_code == 409

    # Move status saved -> applied -> interview
    applied = await client.patch(
        f"/api/v1/applications/{app_id}",
        headers=headers_a,
        json={"status": "applied", "event_note": "Submitted tailored CV v1"},
    )
    assert applied.status_code == 200
    assert applied.json()["status"] == "applied"
    assert applied.json()["applied_at"] is not None
    assert len(applied.json()["events"]) == 2
    assert applied.json()["events"][1]["old_status"] == "saved"
    assert applied.json()["events"][1]["new_status"] == "applied"

    # User B isolation: cannot read, patch, or delete User A's application
    get_b = await client.get(f"/api/v1/applications/{app_id}", headers=headers_b)
    assert get_b.status_code == 404
    patch_b = await client.patch(
        f"/api/v1/applications/{app_id}",
        headers=headers_b,
        json={"status": "rejected"},
    )
    assert patch_b.status_code == 404

    # Export iCalendar feed scoped to User A
    ics_a = await client.get("/api/v1/applications/calendar.ics", headers=headers_a)
    assert ics_a.status_code == 200
    assert ics_a.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VEVENT" in ics_a.text
    assert "NordicAI" in ics_a.text

    ics_b = await client.get("/api/v1/applications/calendar.ics", headers=headers_b)
    assert ics_b.status_code == 200
    assert "BEGIN:VEVENT" not in ics_b.text

    deleted = await client.delete(f"/api/v1/applications/{app_id}", headers=headers_a)
    assert deleted.status_code == 204
