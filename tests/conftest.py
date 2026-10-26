"""Shared fixtures.

Every test runs with the working directory set to a fresh temporary folder, because the
app resolves ``storage/...`` paths relative to the CWD. That keeps tests away from the
real knowledge-base documents, profile and generated files, and from the repo's SQLite
file. No test needs network access, API keys, PostgreSQL or Tectonic.
"""

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from Database.database import Database

REPO_ROOT = Path(__file__).resolve().parent.parent

# Port 1 is never a PostgreSQL server, so Database() always takes the SQLite fallback.
UNREACHABLE_PG = {"host": "127.0.0.1", "port": 1, "database": "missing", "user": "missing", "password": "missing"}


@pytest.fixture(autouse=True)
def isolated_cwd(tmp_path, monkeypatch):
    """Run in an empty temp dir with a ``storage/`` folder and no real credentials."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "storage").mkdir()
    monkeypatch.setenv("CV_MANAGER_SQLITE_PATH", str(tmp_path / "test.sqlite3"))
    for name in ("DEEPSEEK_API_KEY", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "GMAIL_LOOKBACK_DAYS"):
        monkeypatch.delenv(name, raising=False)
    # Code under test calls load_dotenv(); make sure no developer .env leaks in.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    for module in ("ai.deepseek_client", "ai.gmail_client", "Database.database"):
        monkeypatch.setattr(f"{module}.load_dotenv", lambda *args, **kwargs: False)
    return tmp_path


@pytest.fixture
def db(tmp_path):
    """A fresh SQLite-backed Database with the full schema."""
    database = Database(**UNREACHABLE_PG, sqlite_path=str(tmp_path / "test.sqlite3"))
    yield database
    database.close()


@pytest.fixture
def client(db):
    """FastAPI TestClient wired to the temporary database."""
    from backend.app.deps import get_db
    from backend.app.main import app

    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def example_profile(isolated_cwd):
    """Copy the repo's empty example profile into the temp storage folder."""
    shutil.copy(REPO_ROOT / "storage" / "profile.example.json", isolated_cwd / "storage" / "profile.example.json")
    return isolated_cwd / "storage" / "profile.example.json"


@pytest.fixture
def fake_profile(isolated_cwd):
    """A fictional profile.json (never real personal data)."""
    data = {
        "personal_information": {
            "full_name": "Jane Doe",
            "email": "jane@example.com",
            "phone": "+1 555 0100",
            "city": "Springfield",
            "country": "Nowhere",
            "linkedin_url": "https://linkedin.com/in/janedoe",
            "github_url": "https://github.com/janedoe",
        }
    }
    path = isolated_cwd / "storage" / "profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def make_application(db, **overrides):
    """Insert an application directly and return its id."""
    from backend.app.schemas.application import ApplicationCreate
    from backend.app.services import application_service

    fields = {"company": "Acme", "job": "Backend Intern", **overrides}
    return application_service.create_application(db, ApplicationCreate(**fields))["id"]
