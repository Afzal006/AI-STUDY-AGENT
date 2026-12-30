from __future__ import annotations

import hashlib
import json
import re
from typing import Any


class PDFValidationError(ValueError):
    pass


def validate_pdf_bytes(data: bytes, max_mb: int = 15) -> None:
    if not data or not data.startswith(b"%PDF"):
        raise PDFValidationError("Invalid PDF file")
    if len(data) > max_mb * 1024 * 1024:
        raise PDFValidationError(f"PDF exceeds {max_mb} MB")


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_pdf_text(data: bytes) -> tuple[str, int]:
    validate_pdf_bytes(data)
    try:
        import fitz
        document = fitz.open(stream=data, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in document)
            return text, document.page_count
        finally:
            document.close()
    except ImportError as exc:
        raise RuntimeError("PyMuPDF is required for PDF extraction") from exc
    except Exception as exc:
        raise RuntimeError("Unable to extract PDF text") from exc


def analyze_syllabus_text(text: str, filename: str = "") -> tuple[list[dict[str, Any]], str, str]:
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return [], "structural", "No readable text was found."
    topics = []
    current_unit = "General"
    for line in lines:
        if len(line) > 180:
            continue
        if re.match(r"^(unit|module|chapter)\b", line, re.I):
            current_unit = line[:150]
            continue
        topics.append({
            "unit_name": current_unit,
            "title": line[:300],
            "difficulty": 3,
            "importance": 3,
            "estimated_minutes": 60,
        })
    subjects = [{
        "subject_name": filename.rsplit(".", 1)[0] or "General",
        "topics": topics[:200],
    }]
    return subjects, "structural", "Syllabus extracted structurally. Review and edit topics before saving."

