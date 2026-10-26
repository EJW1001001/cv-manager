"""Unit tests for Database helpers that are not covered by the fallback tests."""

from datetime import date, datetime
from unittest.mock import MagicMock

import psycopg
import pytest

from Database.database import Database


def test_sqlite_decodes_only_date_columns(db):
    """Regression: a text column that looks like a date must stay a string."""
    db.execute(
        "INSERT INTO applications(company, job, notes, date_sent) VALUES(%s,%s,%s,%s)",
        ("2026-10-01", "Intern", "2026-10-02", "2026-10-03"),
    )
    row = db.fetch_one("SELECT * FROM applications")
    assert row["company"] == "2026-10-01"
    assert row["notes"] == "2026-10-02"
    assert row["date_sent"] == date(2026, 10, 3)


def test_sqlite_decodes_timestamps(db):
    db.execute(
        "INSERT INTO email_suggestions(message_id, received_at) VALUES(%s,%s)",
        ("<m1>", "2026-10-01 09:30:00"),
    )
    row = db.fetch_one("SELECT received_at, created_at FROM email_suggestions")
    assert row["received_at"] == datetime(2026, 10, 1, 9, 30)
    assert isinstance(row["created_at"], datetime)


def test_invalid_date_text_is_left_untouched():
    assert Database._normalize_value("2026-13-45") == "2026-13-45"
    assert Database._normalize_value(None) is None
    assert Database._normalize_value(5) == 5


def test_sqlite_sql_translation():
    sql = "SELECT * FROM t WHERE a=%s ORDER BY b DESC NULLS LAST, c NULLS FIRST; UPDATE t SET d=NOW()"
    translated = Database._sqlite_compatible_sql(sql)
    assert "%s" not in translated and "?" in translated
    assert "NULLS" not in translated
    assert "CURRENT_TIMESTAMP" in translated


def test_execute_returns_rowcount_on_sqlite(db):
    db.execute("INSERT INTO applications(company, job) VALUES(%s,%s)", ("A", "B"))
    assert db.execute("UPDATE applications SET status=%s", ("Rejected",)) == 1


def test_schema_creation_is_idempotent(db):
    db.ensure_schema()
    db.ensure_schema()
    tables = {row["name"] for row in db.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"applications", "resumes", "resume_drafts", "resume_draft_messages", "email_suggestions"} <= tables


def test_postgres_failure_rolls_back_the_connection():
    """Regression: without rollback one bad statement poisons the shared connection."""
    database = Database.__new__(Database)
    database.use_sqlite = False
    database.connection = MagicMock()
    cursor = database.connection.cursor.return_value.__enter__.return_value
    cursor.execute.side_effect = psycopg.errors.UniqueViolation("duplicate")

    with pytest.raises(psycopg.errors.UniqueViolation):
        database.execute("INSERT ...", (1,))

    database.connection.rollback.assert_called_once()
    database.connection.commit.assert_not_called()


def test_postgres_fetch_does_not_commit():
    database = Database.__new__(Database)
    database.use_sqlite = False
    database.connection = MagicMock()
    cursor = database.connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [{"id": 1}]

    assert database.fetch_all("SELECT 1") == [{"id": 1}]
    database.connection.commit.assert_not_called()


def test_sqlite_params_serialise_dates_explicitly():
    """Python 3.12 deprecated sqlite3's implicit date adapter; convert ourselves."""
    params = Database._sqlite_params((date(2026, 1, 2), datetime(2026, 1, 2, 3, 4, 5), 1))
    assert params == ("2026-01-02", "2026-01-02 03:04:05", 1)
