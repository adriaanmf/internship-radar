import pytest

from app.services.privacy.pdf_parser import MAX_CV_SIZE_BYTES, extract_pdf_text_in_memory
from app.services.privacy.pii_scrubber import build_anonymous_ai_profile_summary, scrub_pii


def test_pii_scrubber_masks_personal_data_but_keeps_skills_and_dates() -> None:
    raw_cv = (
        "Adrian Martinez Fernandez\n"
        "Email: adrian.martinez@example.com | Phone: +34 612 345 678\n"
        "Calle Gran Via 42, 28013 Madrid\n"
        "https://linkedin.com/in/adrian-martinez | https://github.com/adriaanmf\n"
        "Experience (2024-2026): Built REST APIs with Python, FastAPI, PostgreSQL, and Docker.\n"
        "Contact US mobile: (415) 555-0199"
    )
    cleaned = scrub_pii(raw_cv, full_name="Adrian Martinez Fernandez")

    assert "adrian" not in cleaned.lower()
    assert "martinez" not in cleaned.lower()
    assert "adrian.martinez@example.com" not in cleaned
    assert "612 345 678" not in cleaned
    assert "415" not in cleaned
    assert "linkedin.com" not in cleaned
    assert "github.com" not in cleaned
    assert "Gran Via" not in cleaned

    assert "[CANDIDATE]" in cleaned
    assert "[EMAIL]" in cleaned
    assert "[PHONE]" in cleaned
    assert "[LINK]" in cleaned
    assert "[ADDRESS]" in cleaned
    assert "2024-2026" in cleaned
    assert "Python" in cleaned
    assert "FastAPI" in cleaned
    assert "PostgreSQL" in cleaned


def test_anonymous_ai_profile_summary_scrubs_residual_pii() -> None:
    summary = build_anonymous_ai_profile_summary(
        skills=["Python", "FastAPI"],
        experience_level="intern",
        target_roles=["Backend Intern"],
        target_regions=["EU"],
        spoken_languages=["English", "Spanish"],
        sanitized_cv_text="Jane Doe - jane@example.com - Built Docker pipelines.",
        full_name="Jane Doe",
        enable_scrubber=True,
    )
    assert "jane@example.com" not in summary["technical_summary"]
    assert "Jane Doe" not in summary["technical_summary"]
    assert "Docker" in summary["technical_summary"]


def test_pdf_parser_rejects_invalid_extension_size_and_signature() -> None:
    with pytest.raises(ValueError, match="extension"):
        extract_pdf_text_in_memory(b"%PDF-1.4...", filename="resume.docx")

    with pytest.raises(ValueError, match="5 MB"):
        extract_pdf_text_in_memory(b"x" * (MAX_CV_SIZE_BYTES + 1), filename="cv.pdf")

    with pytest.raises(ValueError, match="%PDF-"):
        extract_pdf_text_in_memory(b"NOT_A_PDF", filename="cv.pdf")
