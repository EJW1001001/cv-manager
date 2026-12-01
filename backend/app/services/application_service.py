"""Application tracker CRUD and resume-file storage.

Uploaded resumes are written to ``storage/resumes/`` (git-ignored) and referenced from
the ``resumes`` table by path; the ``file_data`` BYTEA column is legacy and left empty.
"""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from Database.queries import (
    COUNT_RESUME_REFERENCES,
    DELETE_APPLICATION,
    DELETE_RESUME,
    EXPIRE_STALE_APPLICATIONS,
    GET_ALL_APPLICATIONS,
    GET_APPLICATION,
    GET_RESUME,
    INSERT_APPLICATION,
    INSERT_RESUME,
    UPDATE_APPLICATION,
    UPDATE_APPLICATION_RESUME,
)

from ..schemas.application import ApplicationCreate, ApplicationUpdate

RESUME_UPLOAD_DIR = Path("storage/resumes")

# One month and 15 days without an answer.
STALE_AFTER_DAYS = 45

TEXT_FIELDS_WITH_LEGACY_NULLS = (
    "job_description",
    "skills_have",
    "skills_missing",
    "interview_description",
    "notes",
    "job_url",
)


def _normalize(application: dict[str, Any]) -> dict[str, Any]:
    """Replace NULLs in text columns (rows from older schema versions) with ``""``."""
    for field in TEXT_FIELDS_WITH_LEGACY_NULLS:
        if application.get(field) is None:
            application[field] = ""
    return application


def expire_stale_applications(db, today: date | None = None) -> None:
    """Mark unanswered applications sent more than ``STALE_AFTER_DAYS`` ago as Rejected.

    Only ``In Progress`` and ``Pending`` rows change; ``Interview``, ``Accepted`` and rows
    without ``date_sent`` are left alone. ``date_closed`` stays empty because no answer
    arrived.
    """
    cutoff = (today or date.today()) - timedelta(days=STALE_AFTER_DAYS)
    db.execute(EXPIRE_STALE_APPLICATIONS, (cutoff,))


def list_applications(db) -> list[dict[str, Any]]:
    """Return all applications with their resume file info, newest first."""
    expire_stale_applications(db)
    return [_normalize(app) for app in db.fetch_all(GET_ALL_APPLICATIONS)]


def get_application(db, application_id: int) -> dict[str, Any] | None:
    """Return one application with ``resume_*`` fields, or ``None``."""
    application = db.fetch_one(GET_APPLICATION, (application_id,))
    if not application:
        return None

    if application.get("resume_id"):
        resume = db.fetch_one(GET_RESUME, (application["resume_id"],))
        if resume:
            application["resume_filename"] = resume.get("filename")
            application["resume_filepath"] = resume.get("filepath")
            application["resume_file_type"] = resume.get("file_type")

    return _normalize(application)


def update_application(db, application_id: int, payload: ApplicationUpdate) -> dict[str, Any] | None:
    """Overwrite all editable fields; returns the updated row or ``None`` if missing."""
    db.execute(
        UPDATE_APPLICATION,
        (
            payload.company,
            payload.job,
            payload.status,
            payload.date_sent,
            payload.date_closed,
            payload.resume_id,
            payload.job_description,
            payload.skills_have,
            payload.skills_missing,
            payload.ats_score,
            payload.keyword_match,
            payload.interest_level,
            payload.interview,
            payload.interview_date,
            payload.interview_description,
            payload.notes,
            payload.job_url,
            application_id,
        ),
    )
    return get_application(db, application_id)


def delete_application(db, application_id: int) -> bool:
    """Delete an application (and its now-unused resume). ``False`` if it did not exist."""
    application = db.fetch_one(GET_APPLICATION, (application_id,))
    if not application:
        return False

    db.execute(DELETE_APPLICATION, (application_id,))

    resume_id = application.get("resume_id")
    if resume_id is not None:
        _delete_resume_if_unused(db, resume_id)
    return True


def _delete_resume_if_unused(db, resume_id: int) -> None:
    # Resumes can be shared by several applications/drafts; only remove orphans.
    references = db.fetch_one(COUNT_RESUME_REFERENCES, (resume_id, resume_id))
    if references and references["total"]:
        return

    resume = db.fetch_one(GET_RESUME, (resume_id,))
    db.execute(DELETE_RESUME, (resume_id,))

    filepath = resume.get("filepath") if resume else None
    if filepath:
        path = Path(filepath)
        # Only delete files the app itself stored under storage/.
        if path.resolve().is_relative_to(Path("storage").resolve()):
            path.unlink(missing_ok=True)


def create_application(
    db,
    payload: ApplicationCreate,
    filename: str | None = None,
    file_bytes: bytes | None = None,
    file_type: str | None = None,
) -> dict[str, Any]:
    """Insert an application dated today, optionally storing and linking a resume file."""
    resume_id = None
    if file_bytes is not None:
        destination = _store_resume_file(filename, file_bytes)
        resume = db.execute_returning(
            INSERT_RESUME, (filename, str(destination), file_type, None)
        )
        resume_id = resume["id"] if resume else None

    created = db.execute_returning(
        INSERT_APPLICATION,
        (
            payload.company,
            payload.job,
            payload.status,
            date.today(),
            resume_id,
            payload.job_description,
            payload.skills_have,
            payload.skills_missing,
            payload.ats_score,
            payload.keyword_match,
            payload.interest_level,
            payload.notes,
            payload.job_url,
        ),
    )
    return get_application(db, created["id"])


def _store_resume_file(filename: str | None, file_bytes: bytes) -> Path:
    """Write an uploaded resume under ``storage/resumes`` and return its path.

    Many CVs share the same display name (e.g. "Jane Doe CV.pdf"), so the file on disk
    gets a unique prefix; the original name is kept in the DB for downloads. Only the
    base name is used, which also blocks ``../`` path traversal in the upload name.
    """
    RESUME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    safe_name = Path(filename or "resume").name or "resume"
    destination = RESUME_UPLOAD_DIR / f"{stamp}_{uuid4().hex[:8]}_{safe_name}"
    destination.write_bytes(file_bytes)
    return destination


def attach_resume(
    db, application_id: int, filename: str | None, file_bytes: bytes, file_type: str
) -> dict[str, Any]:
    """Store a resume file and link it to an existing application."""
    destination = _store_resume_file(filename, file_bytes)

    resume = db.execute_returning(
        INSERT_RESUME, (filename, str(destination), file_type, None)
    )
    resume_id = resume["id"] if resume else None

    db.execute(UPDATE_APPLICATION_RESUME, (resume_id, application_id))

    return {
        "resume_id": resume_id,
        "resume_filename": filename,
        "resume_filepath": str(destination),
    }
