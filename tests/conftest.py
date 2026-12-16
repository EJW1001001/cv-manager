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
    for name in (
        "DEEPSEEK_API_KEY", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "GMAIL_LOOKBACK_DAYS", "GMAIL_OWNER_EMAIL",
        "APP_ENV", "COOKIE_SECURE", "ALLOW_REGISTRATION", "SESSION_TTL_HOURS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")
    # Code under test calls load_dotenv(); make sure no developer .env leaks in.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    for module in ("ai.deepseek_client", "ai.gmail_client", "Database.database", "backend.app.main"):
        monkeypatch.setattr(f"{module}.load_dotenv", lambda *args, **kwargs: False)
    return tmp_path


@pytest.fixture(autouse=True)
def no_postgres(monkeypatch):
    """Never reach a PostgreSQL server, not even a local one.

    Without this, every ``Database()`` first tries to connect (and on Windows waits for the
    connect timeout), which made the suite take minutes and could touch a developer's real DB.
    """
    import psycopg

    def refuse(*args, **kwargs):
        raise psycopg.OperationalError("PostgreSQL is disabled in tests")

    monkeypatch.setattr("Database.database.psycopg.connect", refuse)


@pytest.fixture(autouse=True)
def fast_auth(monkeypatch):
    """Cheap password hashing and clean login throttling for every test."""
    from backend.app.services import auth_service

    monkeypatch.setattr(auth_service, "SCRYPT_N", 2**4)
    limiters = (auth_service.login_limiter, auth_service.password_limiter, auth_service.register_limiter)
    for limiter in limiters:
        limiter.reset()
    yield
    for limiter in limiters:
        limiter.reset()


PASSWORD_A = "correct horse battery"
PASSWORD_B = "another long passphrase"


@pytest.fixture
def db(tmp_path):
    """A fresh SQLite-backed Database with the full schema."""
    database = Database(**UNREACHABLE_PG, sqlite_path=str(tmp_path / "test.sqlite3"))
    yield database
    database.close()


@pytest.fixture
def user(db):
    """Id of user A (the first account, so it adopts any legacy data)."""
    from backend.app.services import auth_service

    return auth_service.register(db, "a@example.com", PASSWORD_A, "User A")["id"]


@pytest.fixture
def other_user(db, user):
    """Id of user B, registered after A."""
    from backend.app.services import auth_service

    return auth_service.register(db, "b@example.com", PASSWORD_B, "User B")["id"]


@pytest.fixture
def api_app(db):
    """The FastAPI app wired to the temporary database."""
    from backend.app.deps import get_db
    from backend.app.main import app

    app.dependency_overrides[get_db] = lambda: db
    yield app
    app.dependency_overrides.clear()


def sign_in(test_client, email, password):
    """Log in and make the client send the CSRF header on every request, like the frontend does."""
    response = test_client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    test_client.headers["X-CSRF-Token"] = test_client.cookies.get("cvm_csrf")
    return test_client


@pytest.fixture
def anon_client(api_app):
    """A client with no session."""
    with TestClient(api_app) as test_client:
        yield test_client


@pytest.fixture
def client(api_app, user):
    """TestClient signed in as user A (cookies kept, CSRF header added)."""
    with TestClient(api_app) as test_client:
        yield sign_in(test_client, "a@example.com", PASSWORD_A)


@pytest.fixture
def client_b(api_app, other_user):
    """A second TestClient (own cookie jar) signed in as user B."""
    with TestClient(api_app) as test_client:
        yield sign_in(test_client, "b@example.com", PASSWORD_B)


@pytest.fixture
def example_profile(isolated_cwd):
    """Copy the repo's empty example profile into the temp storage folder."""
    shutil.copy(REPO_ROOT / "storage" / "profile.example.json", isolated_cwd / "storage" / "profile.example.json")
    return isolated_cwd / "storage" / "profile.example.json"


@pytest.fixture
def fake_profile(isolated_cwd, user):
    """A fictional profile.json in user A's folder (never real personal data)."""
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
    path = isolated_cwd / "storage" / "users" / str(user) / "profile.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def make_application(db, user_id, **overrides):
    """Insert an application for ``user_id`` directly and return its id."""
    from backend.app.schemas.application import ApplicationCreate
    from backend.app.services import application_service

    fields = {"company": "Acme", "job": "Backend Intern", **overrides}
    return application_service.create_application(db, user_id, ApplicationCreate(**fields))["id"]
