from dataclasses import dataclass
from datetime import date


@dataclass
class Resume:

    id: int = None

    filename: str = ""

    filepath: str = ""


@dataclass
class Application:

    id: int = None

    company: str = ""

    job: str = ""

    status: str = "In Progress"

    date_sent: date = None

    date_closed: date = None

    resume_id: int = None

    job_description: str = ""

    skills_have: str = ""

    skills_missing: str = ""

    ats_score: int = None

    keyword_match: int = 0

    interest_level: int = 5

    interview: bool = False

    interview_date = None

    interview_description: str = ""

    notes: str = ""

    job_url: str = ""
