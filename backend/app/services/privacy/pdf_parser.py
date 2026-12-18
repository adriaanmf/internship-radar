import io

from pypdf import PdfReader

MAX_CV_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def extract_pdf_text_in_memory(raw_bytes: bytes, filename: str | None = None) -> str:
    """Validate and extract plain text from a PDF strictly in RAM without touching disk."""
    if filename is not None and not filename.lower().endswith(".pdf"):
        raise ValueError("Uploaded file must have a .pdf extension")
    if not raw_bytes:
        raise ValueError("Uploaded PDF file is empty")
    if len(raw_bytes) > MAX_CV_SIZE_BYTES:
        raise ValueError("Uploaded PDF exceeds the 5 MB limit")
    if not raw_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature (expected %PDF- header)")

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages_text = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:
        raise ValueError("Could not parse PDF document") from exc

    extracted = "\n".join(part.strip() for part in pages_text if part.strip()).strip()
    if not extracted:
        raise ValueError("No readable text found in PDF")
    return extracted
