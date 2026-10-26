import io
import json
from pathlib import Path

from ai import deepseek_client
from ai.knowledge_base import load_base_document, load_characteristics_document

APPLICATION_STATUSES = ["In Progress", "Interview", "Accepted", "Rejected", "Pending"]
CV_CHAR_LIMIT = 15000
POSTING_CHAR_LIMIT = 20000


class AssistantInputError(ValueError):
    pass


def extract_cv_text(filename, file_bytes):
    suffix = Path(filename or "").suffix.lower()
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        elif suffix == ".docx":
            from docx import Document

            document = Document(io.BytesIO(file_bytes))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        elif suffix == ".json":
            text = json.dumps(json.loads(file_bytes.decode("utf-8-sig")), ensure_ascii=False, indent=1)
        else:
            text = file_bytes.decode("utf-8-sig", errors="replace")
    except Exception as error:
        raise AssistantInputError(f"Could not read the CV file ({filename}): {error}") from error

    text = text.strip()
    if not text:
        raise AssistantInputError(
            f"No text could be extracted from {filename}. If it is a scanned PDF, upload a DOCX or text version."
        )
    return text[:CV_CHAR_LIMIT]


def _knowledge_base_cv():
    # Without an uploaded CV, fall back to the Resume Generator's Knowledge Base.
    parts = [load_base_document().strip(), load_characteristics_document().strip()]
    return "\n\n".join(part for part in parts if part)[:CV_CHAR_LIMIT]


def _int_in_range(value, low, high, default):
    try:
        return max(low, min(high, int(round(float(value)))))
    except (TypeError, ValueError):
        return default


def _as_text(value):
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "").strip()


def analyze(job_posting, job_url="", cv_filename=None, cv_bytes=None):
    job_posting = (job_posting or "").strip()
    if not job_posting:
        raise AssistantInputError("Paste the job description first.")

    if cv_bytes:
        cv_text, cv_source = extract_cv_text(cv_filename, cv_bytes), "uploaded_cv"
    else:
        cv_text, cv_source = _knowledge_base_cv(), "knowledge_base"

    result = deepseek_client.analyze_application(
        job_posting[:POSTING_CHAR_LIMIT], job_url.strip(), cv_text, APPLICATION_STATUSES
    )

    status = result.get("status")
    ats_score = result.get("ats_score")
    return {
        "company": _as_text(result.get("company")),
        "job_title": _as_text(result.get("job_title") or result.get("job")),
        "job_description": _as_text(result.get("job_description")) or job_posting,
        "skills_have": _as_text(result.get("skills_have")),
        "skills_missing": _as_text(result.get("skills_missing")),
        "status": status if status in APPLICATION_STATUSES else "In Progress",
        "job_url": _as_text(result.get("job_url")) or job_url.strip(),
        "ats_score": None if ats_score is None else _int_in_range(ats_score, 0, 100, None),
        "keyword_match": _int_in_range(result.get("keyword_match"), 0, 100, 0),
        "interest_level": _int_in_range(result.get("interest_level"), 1, 10, 5),
        "notes": _as_text(result.get("notes")),
        "cv_source": cv_source,
    }
