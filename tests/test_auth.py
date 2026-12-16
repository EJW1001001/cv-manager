"""Accounts, sessions, CSRF, throttling, security headers and the legacy-data adoption."""

import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import config
from backend.app.services import auth_service, job_runner
from tests.conftest import PASSWORD_A, PASSWORD_B, sign_in

NEW_USER = {"email": "New@Example.com", "password": "a perfectly fine password", "display_name": " Nia "}


# --- register / login / logout / me -------------------------------------------


def test_register_signs_in_and_returns_user(anon_client):
    response = anon_client.post("/api/auth/register", json=NEW_USER)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.com"  # normalised to lower case
    assert body["display_name"] == "Nia"
    assert body["created_at"].endswith("Z")
    assert set(body) == {"id", "email", "display_name", "created_at"}  # never the hash
    assert anon_client.get("/api/auth/me").json()["id"] == body["id"]


def test_cookie_attributes(anon_client):
    response = anon_client.post("/api/auth/register", json=NEW_USER)
    cookies = {c.split("=")[0]: c.lower() for c in response.headers.get_list("set-cookie")}
    assert "httponly" in cookies["cvm_session"] and "samesite=lax" in cookies["cvm_session"]
    assert "httponly" not in cookies["cvm_csrf"] and "samesite=lax" in cookies["cvm_csrf"]
    assert "secure" not in cookies["cvm_session"]
    assert "max-age=604800" in cookies["cvm_session"]  # 168 h default


def test_cookies_are_secure_when_configured(anon_client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "1")
    monkeypatch.setenv("SESSION_TTL_HOURS", "2")
    response = anon_client.post("/api/auth/register", json=NEW_USER)
    for cookie in response.headers.get_list("set-cookie"):
        assert "secure" in cookie.lower() and "max-age=7200" in cookie.lower()
    assert "max-age=31536000" in response.headers["strict-transport-security"]


def test_password_is_stored_as_scrypt_hash(anon_client, db):
    anon_client.post("/api/auth/register", json=NEW_USER)
    stored = db.fetch_one("SELECT password_hash FROM users")["password_hash"]
    assert stored.startswith("scrypt$") and NEW_USER["password"] not in stored


@pytest.mark.parametrize("password", ["short", "x" * 9, " " * 12, "x" * 257])
def test_weak_password_rejected(anon_client, password):
    response = anon_client.post("/api/auth/register", json={**NEW_USER, "password": password})
    assert response.status_code == 400 and response.json() == {"detail": "weak_password"}


def test_password_equal_to_email_is_weak(anon_client):
    response = anon_client.post(
        "/api/auth/register", json={"email": "someone@example.com", "password": "someone@example.com"}
    )
    assert response.json() == {"detail": "weak_password"}


def test_duplicate_email_is_rejected_case_insensitively(anon_client):
    assert anon_client.post("/api/auth/register", json=NEW_USER).status_code == 201
    response = anon_client.post("/api/auth/register", json={**NEW_USER, "email": "NEW@example.COM"})
    assert response.status_code == 409 and response.json() == {"detail": "email_taken"}


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "two@@example.com", "spa ce@example.com"])
def test_invalid_email_rejected(anon_client, email):
    response = anon_client.post("/api/auth/register", json={**NEW_USER, "email": email})
    assert response.status_code == 400 and response.json() == {"detail": "invalid_email"}


def test_registration_can_be_disabled(anon_client, monkeypatch):
    monkeypatch.setenv("ALLOW_REGISTRATION", "0")
    response = anon_client.post("/api/auth/register", json=NEW_USER)
    assert response.status_code == 403 and response.json() == {"detail": "registration_disabled"}


def test_registration_is_off_by_default_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    assert config.allow_registration() is False
    monkeypatch.setenv("ALLOW_REGISTRATION", "1")
    assert config.allow_registration() is True


def test_login_logout_me_flow(anon_client, user):
    assert anon_client.get("/api/auth/me").status_code == 401

    response = anon_client.post("/api/auth/login", json={"email": "A@Example.com", "password": PASSWORD_A})
    assert response.status_code == 200 and response.json()["id"] == user
    assert anon_client.get("/api/auth/me").json()["email"] == "a@example.com"

    old_cookie = anon_client.cookies.get("cvm_session")
    csrf = anon_client.cookies.get("cvm_csrf")
    assert anon_client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert anon_client.get("/api/auth/me").status_code == 401

    # The server forgot the session: replaying the old cookie no longer works.
    anon_client.cookies.set("cvm_session", old_cookie)
    assert anon_client.get("/api/auth/me").status_code == 401


def test_logout_without_session_still_clears_cookies(anon_client):
    assert anon_client.post("/api/auth/logout").status_code == 204


def test_logout_requires_csrf_when_signed_in(client):
    del client.headers["X-CSRF-Token"]
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get("/api/auth/me").status_code == 200


def test_login_errors_do_not_reveal_whether_the_account_exists(anon_client, user):
    wrong_password = anon_client.post("/api/auth/login", json={"email": "a@example.com", "password": "nope nope nope"})
    unknown_email = anon_client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope nope nope"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == {"detail": "invalid_credentials"}


# --- throttling ---------------------------------------------------------------


def test_login_is_rate_limited_per_ip_and_email(anon_client, user):
    bad = {"email": "a@example.com", "password": "wrong wrong wrong"}
    for _ in range(auth_service.LOGIN_MAX_FAILURES_PER_ACCOUNT):
        assert anon_client.post("/api/auth/login", json=bad).status_code == 401

    blocked = anon_client.post("/api/auth/login", json=bad)
    assert blocked.status_code == 429 and blocked.json() == {"detail": "rate_limited"}
    assert 1 <= int(blocked.headers["retry-after"]) <= auth_service.LOGIN_WINDOW_SECONDS

    # Even the right password is refused while locked out...
    right = anon_client.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD_A})
    assert right.status_code == 429
    # ...but another account from the same IP is unaffected.
    other = anon_client.post("/api/auth/login", json={"email": "b@example.com", "password": "wrong wrong wrong"})
    assert other.status_code == 401


def test_rate_limit_window_expires_and_success_resets():
    now = [0.0]
    limiter = auth_service.LoginRateLimiter(max_per_account=2, max_per_ip=10, window_seconds=60, clock=lambda: now[0])
    limiter.record_failure("1.1.1.1", "a@x.com")
    limiter.record_failure("1.1.1.1", "a@x.com")
    with pytest.raises(auth_service.AuthError) as error:
        limiter.check("1.1.1.1", "a@x.com")
    assert error.value.status_code == 429 and error.value.retry_after == 60

    now[0] = 61.0
    limiter.check("1.1.1.1", "a@x.com")  # window passed

    limiter.record_failure("1.1.1.1", "a@x.com")
    limiter.record_success("1.1.1.1", "a@x.com")
    limiter.record_failure("1.1.1.1", "a@x.com")
    limiter.check("1.1.1.1", "a@x.com")  # only one failure counts after the reset


def test_ip_wide_limit_blocks_email_spraying():
    limiter = auth_service.LoginRateLimiter(max_per_account=5, max_per_ip=3, window_seconds=60)
    for index in range(3):
        limiter.record_failure("9.9.9.9", f"user{index}@x.com")
    with pytest.raises(auth_service.AuthError):
        limiter.check("9.9.9.9", "fresh@x.com")
    limiter.check("8.8.8.8", "fresh@x.com")


# --- sessions ------------------------------------------------------------------


def test_forged_or_garbage_cookie_is_rejected(anon_client, user):
    for value in ("garbage", "a.b", ".", "token." + "0" * 32):
        anon_client.cookies.set("cvm_session", value)
        assert anon_client.get("/api/auth/me").status_code == 401


def test_cookie_signed_with_another_key_is_rejected(api_app, user, monkeypatch):
    with TestClient(api_app) as test_client:
        sign_in(test_client, "a@example.com", PASSWORD_A)
        assert test_client.get("/api/auth/me").status_code == 200
        monkeypatch.setenv("SECRET_KEY", "a-different-secret-key-entirely")
        assert test_client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(client, db):
    db.execute("UPDATE sessions SET expires_at=%s", (auth_service._now() - timedelta(seconds=1),))
    assert client.get("/api/auth/me").status_code == 401


def test_session_ttl_is_applied(anon_client, db, user, monkeypatch):
    monkeypatch.setenv("SESSION_TTL_HOURS", "1")
    anon_client.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD_A})
    row = db.fetch_one("SELECT created_at, expires_at FROM sessions")
    assert row["expires_at"] - row["created_at"] == timedelta(hours=1)


def test_only_the_token_hash_is_stored(client, db):
    token = client.cookies.get("cvm_session").rpartition(".")[0]
    stored = db.fetch_one("SELECT token_hash FROM sessions")["token_hash"]
    assert token not in stored and len(stored) == 64


# --- CSRF ----------------------------------------------------------------------


def test_mutations_need_the_csrf_header(client):
    payload = {"company": "Acme", "job": "Dev"}
    good = client.headers["X-CSRF-Token"]

    del client.headers["X-CSRF-Token"]
    missing = client.post("/api/applications", data=payload)
    assert missing.status_code == 403 and missing.json() == {"detail": "csrf_failed"}

    wrong = client.post("/api/applications", data=payload, headers={"X-CSRF-Token": "x" * 64})
    assert wrong.status_code == 403

    # A header that matches a forged cookie is still wrong: it must be this session's token.
    client.cookies.set("cvm_csrf", "forged")
    forged = client.post("/api/applications", data=payload, headers={"X-CSRF-Token": "forged"})
    assert forged.status_code == 403

    client.cookies.set("cvm_csrf", good)
    assert client.post("/api/applications", data=payload, headers={"X-CSRF-Token": good}).status_code == 201


def test_reads_do_not_need_csrf(client):
    del client.headers["X-CSRF-Token"]
    assert client.get("/api/applications").status_code == 200


def test_every_mutating_route_enforces_csrf(client, api_app):
    del client.headers["X-CSRF-Token"]
    checked = 0
    for method, path in api_operations(api_app):
        if path in PUBLIC_PATHS or method not in {"POST", "PUT", "PATCH", "DELETE"}:
            continue
        response = client.request(method, _concrete(path))
        assert response.status_code == 403, (method, path, response.status_code)
        checked += 1
    assert checked >= 15


# --- 401 everywhere --------------------------------------------------------------

PUBLIC_PATHS = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/logout"}


def api_operations(app):
    """Every ``(METHOD, path)`` of the app, read from its OpenAPI schema (routers are included lazily)."""
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/"):
            for method in methods:
                yield method.upper(), path


def _concrete(path):
    for name in ("job_id", "draft_id", "application_id", "suggestion_id"):
        path = path.replace("{" + name + "}", "1")
    return path


def test_every_api_route_requires_a_session(anon_client, api_app):
    checked = 0
    for method, path in api_operations(api_app):
        if path in PUBLIC_PATHS:
            continue
        response = anon_client.request(method, _concrete(path))
        assert response.status_code == 401, (method, path, response.status_code)
        checked += 1
    assert checked >= 30  # sanity: the route table was actually walked


def test_each_router_is_covered(api_app):
    prefixes = {"/api/applications", "/api/ats", "/api/dashboard", "/api/inbox", "/api/profile", "/api/auth"}
    seen = {"/api/" + path.split("/")[2] for _, path in api_operations(api_app) if path.count("/") > 2}
    assert prefixes <= seen


# --- change password -------------------------------------------------------------


def test_change_password_flow(api_app, user):
    with TestClient(api_app) as first, TestClient(api_app) as second:
        sign_in(first, "a@example.com", PASSWORD_A)
        sign_in(second, "a@example.com", PASSWORD_A)

        wrong = first.post("/api/auth/change-password", json={"current_password": "nope nope nope", "new_password": "brand new password"})
        assert wrong.status_code == 401 and wrong.json() == {"detail": "invalid_credentials"}
        weak = first.post("/api/auth/change-password", json={"current_password": PASSWORD_A, "new_password": "short"})
        assert weak.status_code == 400 and weak.json() == {"detail": "weak_password"}

        done = first.post("/api/auth/change-password", json={"current_password": PASSWORD_A, "new_password": "brand new password"})
        assert done.status_code == 204
        assert first.get("/api/auth/me").status_code == 200  # this session survives
        assert second.get("/api/auth/me").status_code == 401  # the others do not

    with TestClient(api_app) as fresh:
        old = fresh.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD_A})
        assert old.status_code == 401
        assert fresh.post("/api/auth/login", json={"email": "a@example.com", "password": "brand new password"}).status_code == 200


def test_change_password_attempts_are_throttled(client):
    body = {"current_password": "nope nope nope", "new_password": "brand new password"}
    for _ in range(auth_service.LOGIN_MAX_FAILURES_PER_ACCOUNT):
        assert client.post("/api/auth/change-password", json=body).status_code == 401
    assert client.post("/api/auth/change-password", json=body).status_code == 429


def test_change_password_needs_a_session(anon_client):
    body = {"current_password": "x", "new_password": "y"}
    assert anon_client.post("/api/auth/change-password", json=body).status_code == 401


# --- security headers / startup ------------------------------------------------------


def test_security_headers_are_sent(anon_client):
    response = anon_client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers
    assert anon_client.post("/api/auth/login", json={"email": "x@y.zz", "password": "p"}).headers["cache-control"] == "no-store"


def test_production_refuses_to_start_without_a_strong_secret(api_app, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(RuntimeError, match="SECRET_KEY is required"), TestClient(api_app):
        pass

    for weak in ("change-me", "too-short"):
        monkeypatch.setenv("SECRET_KEY", weak)
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            config.validate_startup()

    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    config.validate_startup()
    with TestClient(api_app):
        pass


def test_development_without_secret_key_still_works(api_app, user, monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    monkeypatch.setattr(config, "_ephemeral_secret", None)
    with TestClient(api_app) as test_client:
        sign_in(test_client, "a@example.com", PASSWORD_A)
        assert test_client.get("/api/auth/me").status_code == 200


# --- jobs belong to their user ------------------------------------------------------------


def test_jobs_are_only_visible_to_their_owner(client, client_b, user, other_user):
    job_id = job_runner.start_job(lambda: time.sleep(0.3), owner=user)

    assert client_b.get(f"/api/ats/jobs/{job_id}").status_code == 404
    assert client_b.get(f"/api/inbox/jobs/{job_id}").status_code == 404
    assert client_b.post(f"/api/ats/jobs/{job_id}/cancel").status_code == 404
    assert client_b.post(f"/api/inbox/jobs/{job_id}/cancel").status_code == 404
    assert job_runner.get_job(job_id, other_user) is None
    assert job_runner.get_job(job_id, user)["status"] == "running"  # B's attempts changed nothing

    assert client.get(f"/api/ats/jobs/{job_id}").status_code == 200
    assert client.post(f"/api/ats/jobs/{job_id}/cancel").status_code == 204


# --- adoption of the pre-login data ----------------------------------------------------------


def _seed_legacy(db, root):
    """Rows and files as the single-user version left them (no user_id, files under storage/)."""
    storage = root / "storage"
    (storage / "resumes").mkdir(exist_ok=True)
    (storage / "resumes" / "cv.pdf").write_bytes(b"%PDF cv")
    (storage / "resumes" / "draft_1_x.pdf").write_bytes(b"%PDF draft")
    for name, text in (
        ("profile.json", '{"personal_information": {"full_name": "Legacy Person"}}'),
        ("base_document.tex", "LEGACY TEX"),
        ("characteristics_document.md", "# legacy"),
        ("prompts.json", '{"fix_latex": "Legacy prompt"}'),
    ):
        (storage / name).write_text(text, encoding="utf-8")

    resume = db.execute_returning(
        "INSERT INTO resumes(filename, filepath, file_type) VALUES(%s,%s,%s) RETURNING id",
        ("cv.pdf", str(storage / "resumes" / "cv.pdf"), "pdf"),
    )
    db.execute(
        "INSERT INTO applications(company, job, resume_id) VALUES(%s,%s,%s)", ("Legacy Co", "Dev", resume["id"])
    )
    db.execute(
        "INSERT INTO resume_drafts(job_description, resume_json, pdf_path) VALUES(%s,%s,%s)",
        ("job", "{}", str(storage / "resumes" / "draft_1_x.pdf")),
    )
    db.execute("INSERT INTO email_suggestions(message_id, subject) VALUES(%s,%s)", ("<legacy>", "Hi"))
    db.execute("INSERT INTO profile(id, data) VALUES(1, %s)", ('[{"id":"s","title":"S","fields":[]}]',))


def test_first_user_adopts_legacy_data_and_second_does_not(db, isolated_cwd):
    _seed_legacy(db, isolated_cwd)

    first = auth_service.register(db, "owner@example.com", PASSWORD_A)["id"]
    second = auth_service.register(db, "guest@example.com", PASSWORD_B)["id"]

    for table in ("applications", "resumes", "resume_drafts", "email_suggestions", "profile"):
        assert db.fetch_one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=%s", (first,))["n"] == 1, table
        assert db.fetch_one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id IS NULL")["n"] == 0, table
        assert db.fetch_one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id=%s", (second,))["n"] == 0, table

    folder = isolated_cwd / "storage" / "users" / str(first)
    assert (folder / "resumes" / "cv.pdf").read_bytes() == b"%PDF cv"
    assert (folder / "resumes" / "draft_1_x.pdf").read_bytes() == b"%PDF draft"
    assert (folder / "base_document.tex").read_text() == "LEGACY TEX"
    assert (folder / "characteristics_document.md").read_text() == "# legacy"
    assert (folder / "prompts.json").exists() and (folder / "profile.json").exists()
    for name in ("profile.json", "base_document.tex", "characteristics_document.md", "prompts.json"):
        assert not (isolated_cwd / "storage" / name).exists()
    assert not (isolated_cwd / "storage" / "resumes" / "cv.pdf").exists()

    # The stored paths follow the files, so downloads keep working.
    resume = db.fetch_one("SELECT filepath FROM resumes")
    assert (isolated_cwd / resume["filepath"]).read_bytes() == b"%PDF cv"
    assert db.fetch_one("SELECT pdf_path FROM resume_drafts")["pdf_path"].endswith("draft_1_x.pdf")
    assert not (isolated_cwd / "storage" / "users" / str(second)).exists()


def test_adopted_data_is_served_to_the_first_user_only(api_app, db, isolated_cwd):
    _seed_legacy(db, isolated_cwd)
    with TestClient(api_app) as owner, TestClient(api_app) as guest:
        assert owner.post("/api/auth/register", json={"email": "o@example.com", "password": PASSWORD_A}).status_code == 201
        assert guest.post("/api/auth/register", json={"email": "g@example.com", "password": PASSWORD_B}).status_code == 201
        for test_client in (owner, guest):
            test_client.headers["X-CSRF-Token"] = test_client.cookies.get("cvm_csrf")

        apps = owner.get("/api/applications").json()
        assert [a["company"] for a in apps] == ["Legacy Co"]
        assert owner.get(f"/api/applications/{apps[0]['id']}/resume").content == b"%PDF cv"
        assert owner.get("/api/ats/documents").json()["base_document"] == "LEGACY TEX"
        assert owner.get("/api/profile").json()["s"] == {}

        assert guest.get("/api/applications").json() == []
        assert guest.get(f"/api/applications/{apps[0]['id']}/resume").status_code == 404
        assert guest.get("/api/ats/documents").json()["base_document"] != "LEGACY TEX"


def test_adoption_is_idempotent_and_never_overwrites(db, isolated_cwd):
    _seed_legacy(db, isolated_cwd)
    first = auth_service.register(db, "owner@example.com", PASSWORD_A)["id"]
    folder = isolated_cwd / "storage" / "users" / str(first)
    (folder / "base_document.tex").write_text("EDITED AFTER ADOPTION")
    (isolated_cwd / "storage" / "base_document.tex").write_text("RESURRECTED LEGACY FILE")

    auth_service.adopt_legacy_data(db, first)  # re-run (e.g. after a crash)
    auth_service.adopt_legacy_data(db, first)

    assert (folder / "base_document.tex").read_text() == "EDITED AFTER ADOPTION"
    assert db.fetch_one("SELECT COUNT(*) AS n FROM applications")["n"] == 1
    assert (folder / "resumes" / "cv.pdf").read_bytes() == b"%PDF cv"


def test_recovery_finishes_an_interrupted_adoption(db):
    first = auth_service.register(db, "owner@example.com", PASSWORD_A)["id"]
    db.execute("INSERT INTO applications(company, job) VALUES(%s,%s)", ("Orphan", "Dev"))
    auth_service.recover_legacy_adoption(db)
    assert db.fetch_one("SELECT user_id FROM applications")["user_id"] == first


def test_schema_migration_is_idempotent_and_keeps_data(db):
    db.execute("INSERT INTO applications(company, job) VALUES(%s,%s)", ("Keep", "Me"))
    db.ensure_schema()
    db.ensure_schema()
    assert db.fetch_one("SELECT company FROM applications")["company"] == "Keep"


def test_old_database_without_user_columns_is_upgraded(tmp_path):
    """A database file created by the single-user version gets the new columns on start-up."""
    import sqlite3

    from Database.database import Database
    from tests.conftest import UNREACHABLE_PG

    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE applications (id INTEGER PRIMARY KEY AUTOINCREMENT, company TEXT NOT NULL DEFAULT '')")
    old.execute("INSERT INTO applications(company) VALUES('Legacy Co')")
    old.commit()
    old.close()

    upgraded = Database(**UNREACHABLE_PG, sqlite_path=str(path))
    try:
        row = upgraded.fetch_one("SELECT company, user_id FROM applications")
        assert row == {"company": "Legacy Co", "user_id": None}
        owner = auth_service.register(upgraded, "owner@example.com", PASSWORD_A)["id"]
        assert upgraded.fetch_one("SELECT user_id FROM applications")["user_id"] == owner
    finally:
        upgraded.close()
