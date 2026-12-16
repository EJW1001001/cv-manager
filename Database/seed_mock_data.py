"""
Seed the database with random mock applications so the Dashboard and
Applications sections have realistic data to visualize.

Usage (from the project root):

    python -m Database.seed_mock_data --user-email you@example.com
    python -m Database.seed_mock_data --user-email you@example.com --count 60
    python -m Database.seed_mock_data --user-email you@example.com --reset

The rows are created for that (already registered) account only; ``--reset`` deletes just
that account's applications and resumes, never another user's.
"""

import argparse
import random
import sys
from datetime import date, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Database.database import Database

INSERT_MOCK_APPLICATION = """

INSERT INTO applications(

user_id, company, job, status, date_sent, date_closed, resume_id,
job_description, skills_have, skills_missing,
ats_score, keyword_match, interest_level,
interview, interview_date, interview_description,
notes, job_url

)

VALUES(

%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s

)

"""

INSERT_MOCK_RESUME = """

INSERT INTO resumes(user_id, filename, filepath, file_type)

VALUES(%s,%s,%s,%s)

RETURNING id

"""

DELETE_USER_APPLICATIONS = "DELETE FROM applications WHERE user_id=%s"
DELETE_USER_RESUMES = "DELETE FROM resumes WHERE user_id=%s"
GET_USER_ID_BY_EMAIL = "SELECT id FROM users WHERE email=%s"

COMPANIES = [
    "Google", "Microsoft", "Amazon", "Meta", "Netflix", "Spotify",
    "Airbnb", "Stripe", "Shopify", "Datadog", "GitLab", "Figma",
    "Notion", "Palantir", "Snowflake", "Databricks", "Salesforce",
    "Adobe", "Intel", "IBM", "Uber", "Lyft", "Dropbox", "Slack",
    "Atlassian", "Cloudflare", "Twilio", "Zoom", "HubSpot", "Asana",
]

JOBS = [
    "Software Engineer", "Backend Developer", "Frontend Developer",
    "Full Stack Developer", "Data Scientist", "Data Analyst",
    "DevOps Engineer", "Site Reliability Engineer", "Cloud Engineer",
    "Machine Learning Engineer", "QA Engineer", "Product Manager",
    "Mobile Developer", "Platform Engineer", "Security Engineer",
]

STATUSES = ["In Progress", "Interview", "Accepted", "Rejected", "Pending"]
STATUS_WEIGHTS = [35, 20, 10, 25, 10]

SKILLS_HAVE_POOL = [
    "Python", "SQL", "FastAPI", "Django", "React", "TypeScript",
    "Docker", "Git", "REST APIs", "PostgreSQL", "Pandas", "Linux",
]

SKILLS_MISSING_POOL = [
    "Kubernetes", "AWS", "Terraform", "Go", "GraphQL", "Kafka",
    "Rust", "CI/CD", "Redis", "Scala",
]

NOTES_POOL = [
    "Recruiter reached out on LinkedIn.",
    "Referred by a former colleague.",
    "Applied through the company careers page.",
    "Waiting to hear back after the first call.",
    "Strong culture fit, salary range unclear.",
    "",
    "",
]

INTERVIEW_DESCRIPTIONS = [
    "Technical screen - data structures & algorithms",
    "Behavioral round with hiring manager",
    "Onsite loop - system design + coding",
    "Take-home assignment review",
    "Final round with team lead and director",
]

RESUME_FILES = [
    ("Resume_SoftwareEngineer.pdf", "pdf"),
    ("Resume_DataScience.pdf", "pdf"),
    ("Resume_FullStack.docx", "docx"),
]


def random_date_sent(today: date) -> date:
    """A random date within the last ~6 months."""
    days_back = random.randint(0, 180)
    return today - timedelta(days=days_back)


def build_application(today: date, resume_ids: list[int]) -> tuple:
    """Build one random-but-consistent application row (closed dates only for final statuses)."""
    status = random.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
    date_sent = random_date_sent(today)

    date_closed = None
    if status in ("Accepted", "Rejected"):
        date_closed = date_sent + timedelta(days=random.randint(3, 45))
        if date_closed > today:
            date_closed = today

    interview = status in ("Interview", "Accepted") or random.random() < 0.15
    interview_date = None
    interview_description = ""
    if interview:
        interview_date = date_sent + timedelta(days=random.randint(5, 30))
        interview_description = random.choice(INTERVIEW_DESCRIPTIONS)

    company = random.choice(COMPANIES)
    job = random.choice(JOBS)

    return (
        company,
        job,
        status,
        date_sent,
        date_closed,
        random.choice(resume_ids) if resume_ids and random.random() < 0.6 else None,
        f"{job} role at {company}. Looking for someone to help build and scale our platform.",
        ", ".join(random.sample(SKILLS_HAVE_POOL, k=4)),
        ", ".join(random.sample(SKILLS_MISSING_POOL, k=2)),
        random.randint(35, 99),
        random.randint(20, 100),
        random.randint(1, 10),
        interview,
        interview_date,
        interview_description,
        random.choice(NOTES_POOL),
        f"https://careers.{company.lower().replace(' ', '')}.example.com/job/{random.randint(1000, 9999)}",
    )


def seed(db: Database, user_id: int, count: int, reset: bool) -> None:
    """Insert ``count`` mock applications plus three mock resume records for ``user_id``.

    ``--reset`` deletes that user's applications and resumes first, including real ones.
    """
    if reset:
        db.execute(DELETE_USER_APPLICATIONS, (user_id,))
        db.execute(DELETE_USER_RESUMES, (user_id,))

    resume_ids = []
    for filename, file_type in RESUME_FILES:
        row = db.execute_returning(
            INSERT_MOCK_RESUME,
            (user_id, filename, f"/mock/resumes/{filename}", file_type),
        )
        if row:
            resume_ids.append(row["id"])

    today = date.today()
    for _ in range(count):
        db.execute(INSERT_MOCK_APPLICATION, (user_id, *build_application(today, resume_ids)))

    print(f"Inserted {count} mock applications and {len(resume_ids)} mock resumes.")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=40, help="Number of mock applications to create")
    parser.add_argument("--user-email", required=True, help="Email of the registered account to seed")
    parser.add_argument("--reset", action="store_true", help="Delete that user's applications/resumes first")
    args = parser.parse_args()

    db = Database()
    try:
        row = db.fetch_one(GET_USER_ID_BY_EMAIL, (args.user_email.strip().lower(),))
        if row is None:
            sys.exit(f"No account with email {args.user_email!r}: register it first.")
        seed(db, row["id"], args.count, args.reset)
    finally:
        db.close()


if __name__ == "__main__":
    main()
