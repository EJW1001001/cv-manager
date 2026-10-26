"""Pydantic models for the ``/api/applications`` endpoints."""

from datetime import date

from pydantic import BaseModel

# Shared by the Add Application assistant and the inbox agent (and offered to the LLM).
APPLICATION_STATUSES = ["In Progress", "Interview", "Accepted", "Rejected", "Pending"]


class ApplicationOut(BaseModel):
    """A tracked application, joined with its linked resume file (if any)."""

    id: int
    company: str
    job: str
    status: str
    date_sent: date | None = None
    date_closed: date | None = None
    resume_id: int | None = None
    job_description: str
    skills_have: str
    skills_missing: str
    ats_score: int | None = None
    keyword_match: int
    interest_level: int
    interview: bool
    interview_date: date | None = None
    interview_description: str
    notes: str
    job_url: str
    resume_filename: str | None = None
    resume_filepath: str | None = None
    resume_file_type: str | None = None


class ApplicationUpdate(BaseModel):
    """Full replacement of an application's editable fields (``PUT``)."""

    company: str
    job: str
    status: str
    date_sent: date | None = None
    date_closed: date | None = None
    resume_id: int | None = None
    job_description: str
    skills_have: str
    skills_missing: str
    ats_score: int | None = None
    keyword_match: int
    interest_level: int
    interview: bool
    interview_date: date | None = None
    interview_description: str
    notes: str
    job_url: str


class ApplicationCreate(BaseModel):
    """Fields accepted when creating an application; ``date_sent`` is set to today."""

    company: str
    job: str
    status: str = "In Progress"
    job_description: str = ""
    skills_have: str = ""
    skills_missing: str = ""
    job_url: str = ""
    interest_level: int = 5
    ats_score: int | None = None
    keyword_match: int = 0
    notes: str = ""


class ApplicationDraftOut(BaseModel):
    """Form pre-fill returned by the Add Application assistant (not saved yet)."""

    company: str
    job_title: str
    job_description: str
    skills_have: str
    skills_missing: str
    status: str
    job_url: str
    ats_score: int | None = None
    keyword_match: int
    interest_level: int
    notes: str
    cv_source: str


class ResumeAttached(BaseModel):
    """Result of uploading a resume file to an existing application."""

    resume_id: int
    resume_filename: str
    resume_filepath: str
