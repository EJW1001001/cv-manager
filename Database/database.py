import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row


class Database:

    def __init__(
        self,
        host="localhost",
        port=5432,
        database="resume_manager",
        user="postgres",
        password="REMOVED_USE_DB_PASSWORD_ENV_VAR"
    ):

        load_dotenv()

        self.connection = psycopg.connect(

            host=os.getenv("DB_HOST", host),
            port=int(os.getenv("DB_PORT", port)),
            dbname=os.getenv("DB_NAME", database),
            user=os.getenv("DB_USER", user),
            password=os.getenv("DB_PASSWORD", password),

            row_factory=dict_row

        )
        self.ensure_schema()

    def execute(self, sql, params=None):

        with self.connection.cursor() as cur:

            cur.execute(sql, params)

            self.connection.commit()

    def execute_returning(self, sql, params=None):

        with self.connection.cursor() as cur:

            cur.execute(sql, params)

            result = cur.fetchone()

            self.connection.commit()

            return result

    def fetch_one(self, sql, params=None):

        with self.connection.cursor() as cur:

            cur.execute(sql, params)

            return cur.fetchone()

    def fetch_all(self, sql, params=None):

        with self.connection.cursor() as cur:

            cur.execute(sql, params)

            return cur.fetchall()

    def close(self):

        self.connection.close()

    def ensure_schema(self):

        self.execute("""
            CREATE TABLE IF NOT EXISTS resumes (
                id SERIAL PRIMARY KEY,
                filename TEXT NOT NULL DEFAULT '',
                filepath TEXT NOT NULL DEFAULT '',
                file_type TEXT NOT NULL DEFAULT '',
                file_data BYTEA
            )
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id SERIAL PRIMARY KEY,
                company TEXT NOT NULL DEFAULT '',
                job TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'In Progress',
                date_sent DATE,
                date_closed DATE,
                resume_id INTEGER,
                job_description TEXT NOT NULL DEFAULT '',
                skills_have TEXT NOT NULL DEFAULT '',
                skills_missing TEXT NOT NULL DEFAULT '',
                ats_score INTEGER,
                keyword_match INTEGER NOT NULL DEFAULT 0,
                interest_level INTEGER NOT NULL DEFAULT 5,
                interview BOOLEAN NOT NULL DEFAULT FALSE,
                interview_date DATE,
                interview_description TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                job_url TEXT NOT NULL DEFAULT ''
            )
        """)

        for statement in [
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS company TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS job TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'In Progress'",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS date_sent DATE",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS date_closed DATE",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS resume_id INTEGER",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS job_description TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS skills_have TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS skills_missing TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS ats_score INTEGER",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS keyword_match INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS interest_level INTEGER NOT NULL DEFAULT 5",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS interview BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS interview_date DATE",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS interview_description TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS notes TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS job_url TEXT NOT NULL DEFAULT ''"
        ]:
            self.execute(statement)

        self.execute("ALTER TABLE applications ALTER COLUMN ats_score DROP NOT NULL")

        for statement in [
            "ALTER TABLE resumes ADD COLUMN IF NOT EXISTS filename TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE resumes ADD COLUMN IF NOT EXISTS filepath TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE resumes ADD COLUMN IF NOT EXISTS file_type TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE resumes ADD COLUMN IF NOT EXISTS file_data BYTEA"
        ]:
            self.execute(statement)

        self.execute("""
            CREATE TABLE IF NOT EXISTS resume_drafts (
                id SERIAL PRIMARY KEY,
                job_description TEXT NOT NULL DEFAULT '',
                admissibility_percent INTEGER NOT NULL DEFAULT 0,
                resume_json JSONB NOT NULL,
                resume_latex TEXT NOT NULL DEFAULT '',
                pdf_path TEXT NOT NULL DEFAULT '',
                docx_path TEXT NOT NULL DEFAULT '',
                resume_id INTEGER REFERENCES resumes(id),
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        self.execute(
            "ALTER TABLE resume_drafts ADD COLUMN IF NOT EXISTS resume_latex TEXT NOT NULL DEFAULT ''"
        )

        self.execute("""
            CREATE TABLE IF NOT EXISTS resume_draft_messages (
                id SERIAL PRIMARY KEY,
                draft_id INTEGER NOT NULL REFERENCES resume_drafts(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)
