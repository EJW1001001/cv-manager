"""Database access layer: one shared connection to PostgreSQL, or SQLite as a fallback.

The rest of the app writes PostgreSQL-flavoured SQL (``%s`` placeholders, ``NOW()``,
``NULLS LAST``, ``Jsonb`` parameters). When PostgreSQL is unreachable the class
transparently switches to a local SQLite file and rewrites those constructs on the
fly, so the app works with zero setup on a fresh machine.

Connection settings come from explicit constructor arguments first, then the
``DB_HOST``/``DB_PORT``/``DB_NAME``/``DB_USER``/``DB_PASSWORD`` environment variables
(``.env`` is loaded automatically), then local defaults. The SQLite file location can
be overridden with ``CV_MANAGER_SQLITE_PATH``.
"""

import json
import logging
import os
import sqlite3
import threading
from datetime import date, datetime
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

# Raised by either engine when a UNIQUE / FOREIGN KEY constraint is violated.
INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg.errors.IntegrityError)

logger = logging.getLogger("uvicorn.error")

DEFAULT_SQLITE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "storage", "cv_manager.sqlite3")

Params = tuple | list | None

# Tables whose rows belong to a user (``resume_draft_messages`` hangs off ``resume_drafts``).
# Hard-coded identifiers: they are interpolated into DDL below.
DOMAIN_TABLES = ("profile", "resumes", "applications", "resume_drafts", "email_suggestions")

# SQLite has no date types, so these columns come back as text and are decoded.
# Only these: decoding every column would turn a note such as "2026-10-01" into a date.
TEMPORAL_COLUMNS = frozenset(
    {"date_sent", "date_closed", "interview_date", "received_at", "created_at", "updated_at", "expires_at"}
)


class Database:
    """Thin wrapper around a PostgreSQL or SQLite connection with a uniform dict-row API.

    Rows are always returned as ``dict`` objects. On SQLite, ISO date / timestamp
    strings are converted back to ``date`` / ``datetime`` so services behave the same
    on both engines.

    Attributes:
        use_sqlite: ``True`` when the PostgreSQL connection failed and SQLite is in use.
        connection: The underlying ``psycopg`` or ``sqlite3`` connection.
    """

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        database: str | None = None,
        user: str | None = None,
        password: str | None = None,
        sqlite_path: str | None = None,
    ) -> None:
        """Connect to PostgreSQL, falling back to SQLite, and create/migrate the schema.

        Args:
            host: PostgreSQL host. Defaults to ``DB_HOST`` or ``localhost``.
            port: PostgreSQL port. Defaults to ``DB_PORT`` or ``5432``.
            database: Database name. Defaults to ``DB_NAME`` or ``resume_manager``.
            user: Database user. Defaults to ``DB_USER`` or ``postgres``.
            password: Database password. Defaults to ``DB_PASSWORD`` (no default value).
            sqlite_path: SQLite fallback file. Defaults to ``CV_MANAGER_SQLITE_PATH`` or
                ``storage/cv_manager.sqlite3``.
        """
        load_dotenv()
        self._sqlite_lock = threading.RLock()
        self.use_sqlite = False

        try:
            self.connection = psycopg.connect(
                host=host or os.getenv("DB_HOST", "localhost"),
                port=int(port or os.getenv("DB_PORT", "5432")),
                dbname=database or os.getenv("DB_NAME", "resume_manager"),
                user=user or os.getenv("DB_USER", "postgres"),
                password=password if password is not None else os.getenv("DB_PASSWORD"),
                row_factory=dict_row,
                connect_timeout=2,
            )
        except (psycopg.Error, OSError, ValueError) as error:
            self.use_sqlite = True
            sqlite_path = sqlite_path or os.getenv("CV_MANAGER_SQLITE_PATH") or DEFAULT_SQLITE_PATH
            # Not silent: if Postgres was expected, "my data disappeared" starts here.
            logger.warning("PostgreSQL unavailable (%s); using SQLite at %s", error, sqlite_path)
            self.connection = sqlite3.connect(sqlite_path, check_same_thread=False)
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA foreign_keys = ON")

        self.ensure_schema()

    def _pg_run(self, sql: str, params: Params, fetch: str | None, commit: bool) -> Any:
        """Run one statement on PostgreSQL, rolling back on error.

        Without the rollback a single failed statement leaves the shared connection in
        "current transaction is aborted" state and every later request fails too.
        """
        try:
            with self.connection.cursor() as cur:
                cur.execute(sql, params)
                result = None
                if fetch == "one":
                    result = cur.fetchone()
                elif fetch == "all":
                    result = cur.fetchall()
                if commit:
                    self.connection.commit()
                return result
        except Exception:
            self.connection.rollback()
            raise

    def execute(self, sql: str, params: Params = None) -> int | None:
        """Execute a write statement and commit it.

        Returns:
            The affected row count on SQLite, ``None`` on PostgreSQL.
        """
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                with self.connection as conn:
                    if params is None:
                        return conn.execute(sql).rowcount
                    return conn.execute(sql, params).rowcount

        self._pg_run(sql, params, fetch=None, commit=True)
        return None

    def execute_returning(self, sql: str, params: Params = None) -> dict | None:
        """Execute a write statement with a ``RETURNING`` clause and return the first row."""
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                with self.connection as conn:
                    result = conn.execute(sql, params or ()).fetchone()
                return self._normalize_row(result) if result is not None else None

        return self._pg_run(sql, params, fetch="one", commit=True)

    def fetch_one(self, sql: str, params: Params = None) -> dict | None:
        """Run a query and return the first row, or ``None`` when there are no rows."""
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                row = self.connection.execute(sql, params or ()).fetchone()
                return self._normalize_row(row) if row is not None else None

        return self._pg_run(sql, params, fetch="one", commit=False)

    def fetch_all(self, sql: str, params: Params = None) -> list[dict]:
        """Run a query and return every row."""
        if self.use_sqlite:
            with self._sqlite_lock:
                sql = self._sqlite_compatible_sql(sql)
                params = self._sqlite_params(params)
                rows = self.connection.execute(sql, params or ()).fetchall()
                return [self._normalize_row(row) for row in rows]

        return self._pg_run(sql, params, fetch="all", commit=False)

    def close(self) -> None:
        """Close the underlying connection."""
        if self.use_sqlite:
            with self._sqlite_lock:
                self.connection.close()
            return
        self.connection.close()

    def ensure_schema(self) -> None:
        """Create missing tables and add columns introduced after the first release.

        This is the project's lightweight migration mechanism: every statement is
        idempotent (``IF NOT EXISTS`` / column checks), so it runs on every start-up.
        """
        if self.use_sqlite:
            self._ensure_sqlite_schema()
            return

        self.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                display_name TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id SERIAL PRIMARY KEY,
                token_hash TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                expires_at TIMESTAMP NOT NULL
            )
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY,
                data TEXT NOT NULL,
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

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

        # Multi-user: every domain row belongs to a user. NULL means "legacy single-user
        # data not adopted yet" (see auth_service.adopt_legacy_data).
        for table in DOMAIN_TABLES:
            self.execute(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
            )
        self._ensure_indexes()

    def _ensure_indexes(self) -> None:
        """Create the ``user_id`` / session indexes (same syntax on both engines)."""
        for table in DOMAIN_TABLES:
            self.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_user ON {table}(user_id)")
        self.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_profile_user_unique ON profile(user_id)")
        self.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")

    def _ensure_sqlite_schema(self) -> None:
        """SQLite version of :meth:`ensure_schema` (no ``ADD COLUMN IF NOT EXISTS`` there)."""
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                display_name TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_hash TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP NOT NULL
            )
        """)

        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY,
                data TEXT NOT NULL,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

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

        for table in DOMAIN_TABLES:
            self._ensure_column(table, 'user_id', 'INTEGER REFERENCES users(id) ON DELETE CASCADE')
        self.connection.commit()
        for table in DOMAIN_TABLES:
            self.connection.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_user ON {table}(user_id)")
        self.connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_profile_user_unique ON profile(user_id)")
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
        self.connection.commit()

    def _ensure_column(self, table_name: str, column_name: str, column_sql: str) -> None:
        """Add ``column_name`` to ``table_name`` on SQLite if it does not exist yet.

        Only called with hard-coded identifiers, so the f-string SQL is safe.
        """
        columns = [row[1] for row in self.connection.execute(f'PRAGMA table_info({table_name})').fetchall()]
        if column_name not in columns:
            self.connection.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}')

    def _normalize_row(self, row: Any) -> Any:
        """Convert a ``sqlite3.Row`` to a dict, decoding date columns (see ``TEMPORAL_COLUMNS``)."""
        if row is None:
            return None
        if isinstance(row, sqlite3.Row):
            row = dict(row)
        if not isinstance(row, dict):
            return row
        return {
            key: self._normalize_value(value) if key in TEMPORAL_COLUMNS else value
            for key, value in row.items()
        }

    @staticmethod
    def _normalize_value(value: Any) -> Any:
        """Turn ``YYYY-MM-DD`` into ``date`` and ``YYYY-MM-DD HH:MM:SS`` into ``datetime``.

        SQLite has no date type, so dates come back as text. Any other string is
        returned unchanged (including strings that merely look like dates but are invalid).
        """
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if len(stripped) == 10 and stripped[4] == "-" and stripped[7] == "-":
            try:
                return date.fromisoformat(stripped)
            except ValueError:
                return value
        if len(stripped) == 19 and stripped[10] == " ":
            try:
                return datetime.strptime(stripped, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return value
        return value

    @staticmethod
    def _sqlite_compatible_sql(sql: str) -> str:
        """Rewrite the PostgreSQL-only constructs used by ``Database.queries`` for SQLite."""
        if sql is None:
            return sql
        return (
            sql.replace('NULLS LAST', '')
            .replace('NULLS FIRST', '')
            .replace('%s', '?')
            .replace('NOW()', 'CURRENT_TIMESTAMP')
        )

    @staticmethod
    def _sqlite_params(params: Params) -> tuple | None:
        """Convert parameters SQLite cannot store natively.

        * psycopg ``Json``/``Jsonb`` wrappers become JSON text.
        * ``date``/``datetime`` become ISO text explicitly: sqlite3's implicit date
          adapter is deprecated since Python 3.12. The format is the one the old
          adapter produced, so existing databases keep working.
        """
        if params is None:
            return None
        converted = []
        for value in params:
            if hasattr(value, 'obj') and value.__class__.__name__ in {'Json', 'Jsonb'}:
                converted.append(json.dumps(value.obj))
            elif isinstance(value, datetime):
                converted.append(value.isoformat(" "))
            elif isinstance(value, date):
                converted.append(value.isoformat())
            else:
                converted.append(value)
        return tuple(converted)
