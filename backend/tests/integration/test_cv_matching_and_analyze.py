import io

from httpx import AsyncClient
from pypdf import PdfWriter


def _build_minimal_pdf_bytes(text: str) -> bytes:
    """Create a valid in-memory PDF containing ASCII text without external font files."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_bytes = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")

    from pypdf.generic import (
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
    )

    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)
    resources = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    page[NameObject("/Resources")] = resources

    content_stream = DecodedStreamObject()
    content_stream.set_data(stream_bytes)
    content_ref = writer._add_object(content_stream)
    page[NameObject("/Contents")] = content_ref

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


async def test_cv_upload_scrubs_pii_and_scores_and_analyzes_jobs(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "claire.dubois@example.com",
            "password": "StrongPassword123!",
            "full_name": "Claire Dubois",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    pdf_bytes = _build_minimal_pdf_bytes(
        "Claire Dubois claire.dubois@example.com +33 612345678 Python FastAPI PostgreSQL"
    )
    upload = await client.post(
        "/api/v1/profile/cv",
        headers=headers,
        files={"file": ("claire_cv.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 200
    profile_data = upload.json()
    assert "claire.dubois@example.com" not in (profile_data["sanitized_cv_text"] or "")
    assert "612345678" not in (profile_data["sanitized_cv_text"] or "")
    assert "Claire Dubois" not in (profile_data["sanitized_cv_text"] or "")
    assert "[EMAIL]" in (profile_data["sanitized_cv_text"] or "")
    assert "Python" in profile_data["skills"]
    assert "FastAPI" in profile_data["skills"]
    assert profile_data["cv_version_hash"]

    job_resp = await client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Backend Engineering Intern",
            "company": "ParisTech",
            "location": "Paris, France",
            "raw_text": (
                "Required: Python, FastAPI, PostgreSQL, Docker.\n"
                "Nice to have: Kubernetes.\n"
                "Fluent English required."
            ),
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]
    assert job_resp.json()["match"] is not None
    assert job_resp.json()["match"]["total_score"] > 50.0
    assert "Docker" in job_resp.json()["match"]["missing_required"]

    # Analyze in Spanish and verify structured gap analysis
    analyzed = await client.post(
        f"/api/v1/jobs/{job_id}/analyze",
        headers=headers,
        json={"language": "es"},
    )
    assert analyzed.status_code == 200
    gap = analyzed.json()["gap_analysis"]
    assert gap is not None
    assert gap["language"] == "es"
    assert any("Docker" in item for item in gap["critical_gaps"])

    # List sorted by match
    listed = await client.get("/api/v1/jobs?sort_by=match&min_score=40", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["match"]["total_score"] > 50.0

    # Recompute all matches
    recompute = await client.post("/api/v1/matches/recompute", headers=headers)
    assert recompute.status_code == 200
    assert recompute.json()["processed_jobs"] == 1
    assert recompute.json()["embedding_provider"] == "mock"
