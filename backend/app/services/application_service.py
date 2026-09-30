from datetime import date
from pathlib import Path

from Database.queries import (
    GET_ALL_APPLICATIONS,
    GET_APPLICATION,
    GET_RESUME,
    INSERT_APPLICATION,
    UPDATE_APPLICATION,
    UPDATE_APPLICATION_RESUME,
    DELETE_APPLICATION,
    INSERT_RESUME,
)

RESUME_UPLOAD_DIR = Path("storage/resumes")

TEXT_FIELDS_WITH_LEGACY_NULLS = (
    "job_description",
    "skills_have",
    "skills_missing",
    "interview_description",
    "notes",
    "job_url",
)


def _normalize(application):
    for field in TEXT_FIELDS_WITH_LEGACY_NULLS:
        if application.get(field) is None:
            application[field] = ""
    return application


def list_applications(db):
    return [_normalize(app) for app in db.fetch_all(GET_ALL_APPLICATIONS)]


def get_application(db, application_id):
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


def update_application(db, application_id, payload):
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


def delete_application(db, application_id):
    db.execute(DELETE_APPLICATION, (application_id,))


def create_application(db, payload, filename=None, file_bytes=None, file_type=None):
    resume_id = None
    if file_bytes is not None:
        RESUME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = date.today().strftime("%Y%m%d")
        destination = RESUME_UPLOAD_DIR / f"{timestamp}_{filename}"
        destination.write_bytes(file_bytes)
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


def attach_resume(db, application_id, filename, file_bytes, file_type):
    RESUME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = f"{application_id}_{filename}"
    destination = RESUME_UPLOAD_DIR / safe_name
    destination.write_bytes(file_bytes)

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
