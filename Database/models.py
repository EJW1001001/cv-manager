"""Dataclass mirrors of the main tables.

Not used by the running app (services work with plain dict rows); kept as readable
documentation of the schema. ``Database/database.py`` is the source of truth.
"""

from dataclasses import dataclass
from datetime import date


@dataclass
class Resume:
    """A stored resume file (``resumes`` table)."""

    id: int | None = None

    filename: str = ""

    filepath: str = ""


@dataclass
class Application:
    """A tracked job application (``applications`` table)."""

    id: int | None = None

    company: str = ""

    job: str = ""

    status: str = "In Progress"

    date_sent: date | None = None

    date_closed: date | None = None

    resume_id: int | None = None

    job_description: str = ""

    skills_have: str = ""

    skills_missing: str = ""

    ats_score: int | None = None

    keyword_match: int = 0

    interest_level: int = 5

    interview: bool = False

    interview_date: date | None = None

    interview_description: str = ""

    notes: str = ""

    job_url: str = ""
