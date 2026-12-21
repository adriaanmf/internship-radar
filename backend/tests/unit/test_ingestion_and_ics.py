import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from app.services.calendar.ics_exporter import generate_applications_ics
from app.services.ingestion.arbeitnow import ArbeitnowAdapter
from app.services.ingestion.classifier import (
    classify_modality,
    classify_region_and_country,
    classify_seniority,
    detect_languages_required,
    detect_local_work_auth,
    extract_deadline_iso,
    is_target_entry_level,
    strip_html,
)
from app.services.ingestion.greenhouse import GreenhouseAdapter
from app.services.ingestion.lever import LeverAdapter
from app.services.ingestion.manual_import import (
    build_manual_job_data,
    fetch_job_text_from_url,
    validate_safe_public_url,
)
from app.services.ingestion.remotive import RemotiveAdapter


def test_classifier_region_seniority_languages_and_auth() -> None:
    assert is_target_entry_level("Backend Engineering Intern") is True
    assert is_target_entry_level("Staff Principal Architect") is False
    assert classify_seniority("Software Engineering Co-op") == "coop"
    assert classify_seniority("New Grad Backend Engineer") == "new_grad"

    assert classify_region_and_country("Madrid, Spain") == ("EU", "ES")
    assert classify_region_and_country("Toronto, Canada") == ("NA", "CA")
    assert classify_region_and_country("San Francisco, USA") == ("NA", "US")
    assert classify_region_and_country("Cambridge, MA, USA") == ("NA", "US")
    assert classify_region_and_country("London, Ontario, Canada") == ("NA", "CA")
    assert classify_region_and_country("Cambridge, UK") == ("EU", "GB")
    assert classify_region_and_country("Remote - Worldwide") == ("REMOTE", None)

    assert classify_modality("Berlin (Hybrid)") == "hybrid"
    assert detect_languages_required("Fluent English and Spanish required.") == [
        "English",
        "Spanish",
    ]
    assert detect_local_work_auth("No visa sponsorship available for this role.") is True
    assert extract_deadline_iso("Apply by: 2027-03-15 before midnight") == "2027-03-15"
    assert strip_html("<p>Hello <b>World</b></p>") == "Hello World"


async def test_arbeitnow_and_remotive_adapters_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "arbeitnow.com" in str(request.url):
            page = request.url.params.get("page")
            if page != "1":
                return httpx.Response(200, json={"data": []})
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "slug": "python-intern-berlin",
                            "title": "Python Backend Intern",
                            "company_name": "BerlinLabs",
                            "location": "Berlin, Germany",
                            "remote": False,
                            "tags": ["Python", "Internship"],
                            "description": "<p>English required. Hybrid in Berlin.</p>",
                            "url": "https://arbeitnow.example/1",
                            "created_at": 1735689600,
                        },
                        {
                            "slug": "senior-vp-eng",
                            "title": "VP of Engineering",
                            "company_name": "BigCorp",
                            "location": "Munich",
                            "tags": ["Leadership"],
                            "description": "<p>15 years experience</p>",
                        },
                    ]
                },
            )
        if "remotive.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 999,
                            "title": "Junior Frontend Developer",
                            "company_name": "NorthRemote",
                            "candidate_required_location": "USA, Canada",
                            "tags": ["React"],
                            "description": "<p>Must be authorized to work in the US.</p>",
                            "url": "https://remotive.example/999",
                            "publication_date": "2026-12-01T10:00:00Z",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        arbeitnow_jobs = await ArbeitnowAdapter(http_client=client, max_pages=2).fetch_jobs()
        remotive_jobs = await RemotiveAdapter(http_client=client).fetch_jobs()

    assert len(arbeitnow_jobs) == 1
    assert arbeitnow_jobs[0].region == "EU"
    assert arbeitnow_jobs[0].country_code == "DE"
    assert arbeitnow_jobs[0].modality == "hybrid"

    assert len(remotive_jobs) == 1
    assert remotive_jobs[0].region == "NA"
    assert remotive_jobs[0].requires_local_work_auth is True
    assert remotive_jobs[0].seniority == "junior"


async def test_greenhouse_and_lever_adapters_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "greenhouse.io" in url_str and "broken-board" not in url_str:
            return httpx.Response(
                200,
                content=json.dumps(
                    {
                        "jobs": [
                            {
                                "id": 101,
                                "title": "Software Engineer Intern (Summer 2027)",
                                "location": {"name": "Dublin, Ireland"},
                                "content": "<p>Python and Docker.</p>",
                                "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
                                "updated_at": "2026-12-10T12:00:00Z",
                            }
                        ]
                    }
                ),
            )
        if "lever.co" in str(request.url):
            return httpx.Response(
                200,
                content=json.dumps(
                    [
                        {
                            "id": "lev-1",
                            "text": "ML Intern",
                            "categories": {"location": "Paris, France"},
                            "workplaceType": "remote",
                            "descriptionPlain": "Fluent French and English.",
                            "hostedUrl": "https://jobs.lever.co/mistral/lev-1",
                            "createdAt": 1735689600000,
                        }
                    ]
                ),
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gh_jobs = await GreenhouseAdapter(
            boards=["broken-board", "acme"], http_client=client
        ).fetch_jobs()
        lever_jobs = await LeverAdapter(companies=["mistral"], http_client=client).fetch_jobs()

    assert len(gh_jobs) == 1
    assert gh_jobs[0].country_code == "IE"
    assert gh_jobs[0].seniority == "intern"

    assert len(lever_jobs) == 1
    assert lever_jobs[0].country_code == "FR"
    assert lever_jobs[0].modality == "remote"


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "file:///etc/passwd",
        "http://localhost:8000/secret",
        "http://127.0.0.1:5432",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://[::ffff:127.0.0.1]/admin",
    ],
)
def test_validate_safe_public_url_blocks_ssrf_targets(unsafe_url: str) -> None:
    with pytest.raises(ValueError):
        validate_safe_public_url(unsafe_url)


def test_manual_import_ignores_invalid_calendar_date() -> None:
    job = build_manual_job_data(
        raw_text="Backend Intern\nApply by: 2027-02-30\nBerlin, Germany",
        title="Backend Intern",
        company="EuroLabs",
    )
    assert job.deadline_at is None
    assert job.region == "EU"


def test_generate_applications_ics_formats_and_escapes_events() -> None:
    deadline = datetime(2027, 2, 15, 18, 0, tzinfo=UTC)
    follow_up = deadline - timedelta(days=3)
    app_active = SimpleNamespace(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        status="preparing",
        deadline_at=deadline,
        next_action_at=follow_up,
        notes="Tailor CV; highlight Docker, FastAPI",
        job=SimpleNamespace(
            title="Backend Intern, Platform",
            company="EuroTech",
            url="https://eurotech.example/jobs/1",
        ),
    )
    app_rejected = SimpleNamespace(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        status="rejected",
        deadline_at=deadline,
        next_action_at=None,
        notes=None,
        job=SimpleNamespace(title="Ignored Role", company="OldCorp", url=None),
    )

    ics = generate_applications_ics([app_active, app_rejected])
    assert "BEGIN:VCALENDAR" in ics
    assert "END:VCALENDAR" in ics
    assert "UID:deadline-11111111-1111-1111-1111-111111111111@internship-radar.dev" in ics
    assert "UID:action-11111111-1111-1111-1111-111111111111@internship-radar.dev" in ics
    assert "Backend Intern\\, Platform" in ics
    assert "Tailor CV\\; highlight Docker\\, FastAPI" in ics
    assert "Ignored Role" not in ics


async def test_strip_html_drops_scripts_and_fetch_blocks_ssrf_redirects() -> None:
    cleaned = strip_html(
        "<html><head><style>.x{color:red}</style><script>alert(1)</script></head>"
        "<body><h1>Backend Intern</h1><noscript>Enable JS</noscript><p>FastAPI</p></body></html>"
    )
    assert "alert(1)" not in cleaned
    assert ".x{color:red}" not in cleaned
    assert "Enable JS" not in cleaned
    assert cleaned == "Backend Intern\nFastAPI"

    def redirect_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://93.184.216.34/jobs/redirect-to-local":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
        if str(request.url) == "https://93.184.216.34/jobs/redirect-ok":
            return httpx.Response(302, headers={"location": "/jobs/final"})
        if str(request.url) == "https://93.184.216.34/jobs/final":
            return httpx.Response(
                200,
                text="<title>SWE Intern</title><script>var x=1;</script><p>Python & Docker</p>",
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(redirect_handler),
        follow_redirects=False,
    ) as client:
        with pytest.raises(ValueError, match="local hostnames|non-global IP"):
            await fetch_job_text_from_url(
                "https://93.184.216.34/jobs/redirect-to-local",
                http_client=client,
            )

        title, text = await fetch_job_text_from_url(
            "https://93.184.216.34/jobs/redirect-ok",
            http_client=client,
        )
        assert title == "SWE Intern"
        assert "var x=1" not in text
        assert "Python & Docker" in text
