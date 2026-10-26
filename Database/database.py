import os
import json
import sqlite3
import threading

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
        self._sqlite_lock = threading.RLock()
        self.use_sqlite = False

        try:
            self.connection = psycopg.connect(
                host=os.getenv("DB_HOST", host),
                port=int(os.getenv("DB_PORT", port)),
                dbname=os.getenv("DB_NAME", database),
                user=os.getenv("DB_USER", user),
                password=os.getenv("DB_PASSWORD", password),
                row_factory=dict_row,
                connect_timeout=2,
            )
        except Exception:
            self.use_sqlite = True
            sqlite_path = os.path.join(os.path.dirname(__file__), "..", "cv_manager.sqlite3")
            self.connection = sqlite3.connect(sqlite_path, check_same_thread=False)
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA foreign_keys = ON")

        self.ensure_schema()

    def execute(self, sql, params=None):
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                with self.connection as conn:
                    if params is None:
                        return conn.execute(sql).rowcount
                    return conn.execute(sql, params).rowcount

        with self.connection.cursor() as cur:
            cur.execute(sql, params)
            self.connection.commit()

    def execute_returning(self, sql, params=None):
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                cursor = self.connection.execute(sql, params or ())
                result = cursor.fetchone()
                self.connection.commit()
                return self._normalize_row(result) if result is not None else None

        with self.connection.cursor() as cur:
            cur.execute(sql, params)
            result = cur.fetchone()
            self.connection.commit()
            return result

    def fetch_one(self, sql, params=None):
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                row = self.connection.execute(sql, params or ()).fetchone()
                return self._normalize_row(row) if row is not None else None

        with self.connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def fetch_all(self, sql, params=None):
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                rows = self.connection.execute(sql, params or ()).fetchall()
                return [self._normalize_row(row) for row in rows]

        with self.connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def close(self):
        if self.use_sqlite:
            with self._sqlite_lock:
                self.connection.close()
            return
        self.connection.close()

    def ensure_schema(self):
        if self.use_sqlite:
            self._ensure_sqlite_schema()
            return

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

        self.execute("""
            CREATE TABLE IF NOT EXISTS email_suggestions (
                id SERIAL PRIMARY KEY,
                message_id TEXT NOT NULL UNIQUE,
                from_address TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT '',
                received_at TIMESTAMP,
                snippet TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
                company TEXT NOT NULL DEFAULT '',
                job TEXT NOT NULL DEFAULT '',
                suggested_status TEXT,
                interview_date DATE,
                summary TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

    def _ensure_sqlite_schema(self):
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL DEFAULT '',
                filepath TEXT NOT NULL DEFAULT '',
                file_type TEXT NOT NULL DEFAULT '',
                file_data BLOB
            )
        """)

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                interview BOOLEAN NOT NULL DEFAULT 0,
                interview_date DATE,
                interview_description TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                job_url TEXT NOT NULL DEFAULT ''
            )
        """)

        self._ensure_column('applications', 'company', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'job', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'status', "TEXT NOT NULL DEFAULT 'In Progress'")
        self._ensure_column('applications', 'date_sent', 'DATE')
        self._ensure_column('applications', 'date_closed', 'DATE')
        self._ensure_column('applications', 'resume_id', 'INTEGER')
        self._ensure_column('applications', 'job_description', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'skills_have', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'skills_missing', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'ats_score', 'INTEGER')
        self._ensure_column('applications', 'keyword_match', "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column('applications', 'interest_level', "INTEGER NOT NULL DEFAULT 5")
        self._ensure_column('applications', 'interview', "BOOLEAN NOT NULL DEFAULT 0")
        self._ensure_column('applications', 'interview_date', 'DATE')
        self._ensure_column('applications', 'interview_description', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'notes', "TEXT NOT NULL DEFAULT ''")
        self._ensure_column('applications', 'job_url', "TEXT NOT NULL DEFAULT ''")

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS resume_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_description TEXT NOT NULL DEFAULT '',
                admissibility_percent INTEGER NOT NULL DEFAULT 0,
                resume_json TEXT NOT NULL,
                resume_latex TEXT NOT NULL DEFAULT '',
                pdf_path TEXT NOT NULL DEFAULT '',
                docx_path TEXT NOT NULL DEFAULT '',
                resume_id INTEGER REFERENCES resumes(id),
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self._ensure_column('resume_drafts', 'resume_latex', "TEXT NOT NULL DEFAULT ''")

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS resume_draft_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                draft_id INTEGER NOT NULL REFERENCES resume_drafts(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS email_suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id TEXT NOT NULL UNIQUE,
                from_address TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT '',
                received_at TIMESTAMP,
                snippet TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
                company TEXT NOT NULL DEFAULT '',
                job TEXT NOT NULL DEFAULT '',
                suggested_status TEXT,
                interview_date DATE,
                summary TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.connection.commit()

    def _ensure_column(self, table_name, column_name, column_sql):
        columns = [row[1] for row in self.connection.execute(f'PRAGMA table_info({table_name})').fetchall()]
        if column_name not in columns:
            self.connection.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}')

    def _normalize_row(self, row):
        if row is None:
            return None
        if isinstance(row, sqlite3.Row):
            row = dict(row)
        if not isinstance(row, dict):
            return row

        normalized = {}
        for key, value in row.items():
            normalized[key] = self._normalize_value(value)
        return normalized

    def _normalize_value(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return value
            try:
                from datetime import date, datetime
                if len(stripped) == 10 and stripped[4] == '-' and stripped[7] == '-':
                    return date.fromisoformat(stripped)
                if ' ' in stripped and 'T' not in stripped:
                    try:
                        return datetime.strptime(stripped, '%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        pass
            except Exception:
                pass
        return value

    def _sqlite_compatible_sql(self, sql):
        if sql is None:
            return sql
        return (
            sql.replace('NULLS LAST', '')
            .replace('NULLS FIRST', '')
            .replace('%s', '?')
            .replace('NOW()', 'CURRENT_TIMESTAMP')
        )

    @staticmethod
    def _sqlite_params(params):
        if params is None:
            return None
        converted = []
        for value in params:
            if hasattr(value, 'obj') and value.__class__.__name__ in {'Json', 'Jsonb'}:
                converted.append(json.dumps(value.obj))
            else:
                converted.append(value)
        return tuple(converted)
