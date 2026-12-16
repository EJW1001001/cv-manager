""""Add Application" assistant: turn a pasted job posting (+ optional CV) into form fields.

The LLM output is treated as untrusted: every field is coerced to the expected type and
clamped to its valid range here, so the frontend always receives a well-formed draft.
"""

import io
import json
from pathlib import Path
from typing import Any

from ai import deepseek_client, prompts
from ai.knowledge_base import load_base_document, load_characteristics_document

from ..schemas.application import APPLICATION_STATUSES
from . import user_storage

CV_CHAR_LIMIT = 15000
POSTING_CHAR_LIMIT = 20000


class AssistantInputError(ValueError):
    """The user's input (posting text or CV file) cannot be used. Maps to HTTP 400."""


def extract_cv_text(filename: str | None, file_bytes: bytes) -> str:
    """Extract plain text from an uploaded CV (PDF, DOCX, JSON or any text file).

    Returns:
        The text, truncated to ``CV_CHAR_LIMIT`` characters to bound prompt size.

    Raises:
        AssistantInputError: The file cannot be parsed or contains no text
            (typically a scanned PDF).
    """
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


def _knowledge_base_cv(user_id: int) -> str:
    # Without an uploaded CV, fall back to the user's Resume Generator Knowledge Base.
    parts = [
        load_base_document(user_storage.base_document_path(user_id)).strip(),
        load_characteristics_document(user_storage.characteristics_document_path(user_id)).strip(),
    ]
    return "\n\n".join(part for part in parts if part)[:CV_CHAR_LIMIT]


def _int_in_range(value: Any, low: int, high: int, default: int | None) -> int | None:
    """Parse ``value`` as a rounded int clamped to ``[low, high]``; ``default`` if unparseable."""
    try:
        return max(low, min(high, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


def _as_text(value: Any) -> str:
    """Normalise an LLM field to a string; lists become comma-separated."""
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "").strip()


def analyze(
    user_id: int,
    job_posting: str,
    job_url: str = "",
    cv_filename: str | None = None,
    cv_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Ask DeepSeek to fill the Add Application form.

    Args:
        user_id: The signed-in user; selects their knowledge base and custom prompts.
        job_posting: Raw posting text (any language, may contain page noise).
        job_url: Optional posting URL.
        cv_filename: Name of the uploaded CV, used to pick the parser.
        cv_bytes: Uploaded CV content. When empty, the Resume Generator knowledge base
            (LaTeX template + characteristics document) is used instead.

    Returns:
        A dict matching ``ApplicationDraftOut``; ``cv_source`` says which CV was used.

    Raises:
        AssistantInputError: Empty posting or unreadable CV.
        ai.deepseek_client.DeepSeekError: The LLM call failed.
    """
    job_posting = (job_posting or "").strip()
    if not job_posting:
        raise AssistantInputError("Paste the job description first.")

    if cv_bytes:
        cv_text, cv_source = extract_cv_text(cv_filename, cv_bytes), "uploaded_cv"
    else:
        cv_text, cv_source = _knowledge_base_cv(user_id), "knowledge_base"

    with prompts.use_prompts_path(user_storage.prompts_path(user_id)):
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
