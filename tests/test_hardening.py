"""Security hardening, cross-user matrix and the edge cases found while reviewing the auth work.

Everything here uses temporary SQLite databases and mocked externals (see ``conftest.py``).
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import config, deps
from backend.app.services import (
    ats_service,
    auth_service,
    inbox_service,
    job_runner,
    profile_service,
    user_storage,
)
from Database import seed_mock_data
from Database.database import INTEGRITY_ERRORS, Database
from tests.conftest import PASSWORD_A, PASSWORD_B, REPO_ROOT, make_application, sign_in

# --- non-ASCII credentials must not crash the server ---------------------------------------


def _raw_request(method, cookie=None, csrf=None):
    """A request whose header bytes are latin-1, as a browser (or attacker) can send them."""
    from starlette.requests import Request

    headers = []
    if cookie is not None:
        headers.append((b"cookie", cookie.encode("latin-1")))
    if csrf is not None:
        headers.append((b"x-csrf-token", csrf.encode("latin-1")))
    return Request({"type": "http", "method": method, "path": "/", "headers": headers, "query_string": b""})


def test_non_ascii_session_cookie_is_just_invalid(db, user):
    request = _raw_request("GET", cookie="cvm_session=tok\u00e9n.sig\u00f1")
    with pytest.raises(HTTPException) as error:
        deps.current_session(request, db)
    assert error.value.status_code == 401
    assert auth_service.resolve_session(db, "tok\u00e9n.sig\u00f1") is None
    auth_service.end_session(db, "tok\u00e9n.sig\u00f1")  # no-op, no crash


def test_non_ascii_csrf_header_or_cookie_is_a_403_not_a_500(db, user):
    cookies = auth_service.start_session(db, user)
    session = f"cvm_session={cookies.session_value}"
    for cookie, header in (
        (f"{session}; cvm_csrf=caf\u00e9", "caf\u00e9"),
        (f"{session}; cvm_csrf={cookies.csrf_value}", "caf\u00e9"),
        (f"{session}; cvm_csrf=caf\u00e9", cookies.csrf_value),
    ):
        with pytest.raises(HTTPException) as error:
            deps.current_session(_raw_request("POST", cookie=cookie, csrf=header), db)
        assert error.value.status_code == 403 and error.value.detail == "csrf_failed"
    ok = deps.current_session(
        _raw_request("POST", cookie=f"{session}; cvm_csrf={cookies.csrf_value}", csrf=cookies.csrf_value), db
    )
    assert ok.user["id"] == user


def test_constant_time_equals():
    assert auth_service.constant_time_equals("abc", "abc")
    assert not auth_service.constant_time_equals("abc", "abd")
    assert not auth_service.constant_time_equals("café", "cafe")
    assert not auth_service.constant_time_equals("", "x")
    assert auth_service.constant_time_equals("\ud800", "\ud800")  # lone surrogate does not raise


# --- password hashing ------------------------------------------------------------------------


def test_hashes_are_salted_and_verify_roundtrip():
    first, second = auth_service.hash_password("same password!"), auth_service.hash_password("same password!")
    assert first != second
    assert auth_service.verify_password("same password!", first)
    assert not auth_service.verify_password("same password?", first)


@pytest.mark.parametrize(
    "stored",
    ["", "plain", "bcrypt$1$2$3$4$5", "scrypt$x$8$1$AAAA$AAAA", "scrypt$16$8$1$%%%$AAAA", "a$b$c$d$e$f"],
)
def test_malformed_stored_hashes_never_verify_or_raise(stored):
    assert auth_service.verify_password("whatever password", stored) is False


def test_hash_keeps_its_own_cost_parameters(monkeypatch):
    stored = auth_service.hash_password("a long enough password")
    monkeypatch.setattr(auth_service, "SCRYPT_N", 2**5)  # raising the cost later must not break old hashes
    assert auth_service.verify_password("a long enough password", stored)


def test_login_with_a_corrupt_stored_hash_is_just_invalid_credentials(anon_client, db, user):
    db.execute("UPDATE users SET password_hash=%s", ("garbage",))
    response = anon_client.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD_A})
    assert response.status_code == 401 and response.json() == {"detail": "invalid_credentials"}


def test_unknown_email_login_still_hashes_once(anon_client, monkeypatch):
    calls = []
    original = auth_service.verify_password
    monkeypatch.setattr(auth_service, "verify_password", lambda *a: calls.append(a) or original(*a))
    anon_client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "some password"})
    assert len(calls) == 1  # same work as a real account: no timing oracle


# --- sign-up throttling ----------------------------------------------------------------------


def test_registration_is_throttled_per_ip(anon_client):
    for index in range(auth_service.REGISTER_MAX_PER_IP):
        response = anon_client.post(
            "/api/auth/register", json={"email": f"user{index}@example.com", "password": PASSWORD_A}
        )
        assert response.status_code == 201
    blocked = anon_client.post("/api/auth/register", json={"email": "one-more@example.com", "password": PASSWORD_A})
    assert blocked.status_code == 429 and blocked.json() == {"detail": "rate_limited"}
    assert int(blocked.headers["retry-after"]) >= 1


def test_registration_race_on_the_unique_index_is_email_taken(db, monkeypatch):
    auth_service.register(db, "dup@example.com", PASSWORD_A)
    real_fetch = db.fetch_one
    # Simulate two requests that both passed the "is it taken?" check before either inserted.
    monkeypatch.setattr(
        db, "fetch_one", lambda sql, params=None: None if "FROM users WHERE email" in sql else real_fetch(sql, params)
    )
    with pytest.raises(auth_service.AuthError) as error:
        auth_service.register(db, "dup@example.com", PASSWORD_B)
    assert error.value.code == "email_taken"


def test_limiter_memory_is_pruned():
    limiter = auth_service.LoginRateLimiter(window_seconds=10, clock=lambda: 100.0)
    for index in range(20001):
        limiter._failures[("acct", "ip", f"{index}@x.com")] = MagicMock(
            __bool__=lambda self: False, __len__=lambda self: 0
        )
    limiter.record_failure("1.1.1.1", "x@x.com")
    assert len(limiter._failures) < 20001


# --- client IP behind a proxy ----------------------------------------------------------------


def _request(forwarded=None, peer="10.0.0.1"):
    request = MagicMock()
    request.headers = {"x-forwarded-for": forwarded} if forwarded else {}
    request.client = MagicMock(host=peer) if peer else None
    return request


def test_client_ip_ignores_forwarded_header_by_default():
    assert deps.client_ip(_request("6.6.6.6")) == "10.0.0.1"
    assert deps.client_ip(_request(peer=None)) == "unknown"


def test_client_ip_trusts_only_the_last_forwarded_entry(monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "1")
    assert deps.client_ip(_request("1.1.1.1, 2.2.2.2, 3.3.3.3")) == "3.3.3.3"  # earlier entries are forgeable
    assert deps.client_ip(_request("")) == "10.0.0.1"
    assert deps.client_ip(_request(" , ")) == "10.0.0.1"


def test_config_flags(monkeypatch):
    assert config.trust_proxy_headers() is False
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "yes")
    assert config.trust_proxy_headers() is True
    monkeypatch.setenv("SESSION_TTL_HOURS", "abc")
    assert config.session_ttl_hours() == config.DEFAULT_SESSION_TTL_HOURS
    monkeypatch.setenv("SESSION_TTL_HOURS", "-3")
    assert config.session_ttl_hours() == config.DEFAULT_SESSION_TTL_HOURS


@pytest.mark.parametrize("secret", ["", "change-me", "short"])
def test_production_rejects_weak_secrets(monkeypatch, secret):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", secret)
    with pytest.raises(RuntimeError):
        config.validate_startup()


def test_production_accepts_a_strong_secret_and_warns_without_secure_cookies(monkeypatch, caplog):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    config.validate_startup()
    assert any("COOKIE_SECURE" in record.message for record in caplog.records)


def test_ephemeral_secret_is_used_in_development_without_secret_key(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    monkeypatch.setattr(config, "_ephemeral_secret", None)
    first = config.secret_key()
    assert len(first) >= 32 and config.secret_key() == first


# --- uploads ---------------------------------------------------------------------------------


@pytest.fixture
def small_upload_limit(monkeypatch):
    from backend.app.api import applications

    monkeypatch.setattr(applications, "MAX_UPLOAD_BYTES", 100)


def test_oversized_upload_is_refused_everywhere(client, small_upload_limit, isolated_cwd, user):
    big = ("cv.pdf", b"x" * 101)
    created = client.post("/api/applications", data={"company": "A", "job": "B"}).json()

    assert client.post("/api/applications", data={"company": "A", "job": "B"}, files={"file": big}).status_code == 413
    assert client.post(f"/api/applications/{created['id']}/resume", files={"file": big}).status_code == 413
    assert client.post("/api/applications/analyze", data={"job_description": "J"}, files={"file": big}).status_code == 413
    assert not (isolated_cwd / "storage" / "users" / str(user) / "resumes").exists()  # nothing was written
    assert len(client.get("/api/applications").json()) == 1  # the refused create did not insert a row


def test_upload_at_the_limit_is_accepted(client, small_upload_limit):
    response = client.post(
        "/api/applications", data={"company": "A", "job": "B"}, files={"file": ("cv.pdf", b"x" * 100)}
    )
    assert response.status_code == 201


def test_only_pdfs_are_displayed_inline(client):
    app_id = client.post("/api/applications", data={"company": "A", "job": "B"}).json()["id"]
    client.post(f"/api/applications/{app_id}/resume", files={"file": ("page.html", b"<script>alert(1)</script>")})
    response = client.get(f"/api/applications/{app_id}/resume")
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_upload_names_cannot_escape_the_users_folder(client, isolated_cwd, user):
    for name in ("../../../evil.pdf", "..\\..\\evil.pdf", "/etc/passwd", "a/b/c.pdf"):
        client.post("/api/applications", data={"company": "A", "job": "B"}, files={"file": (name, b"x")})
    folder = isolated_cwd / "storage" / "users" / str(user) / "resumes"
    stored = list(folder.iterdir())
    assert len(stored) == 4 and all(path.parent == folder for path in stored)
    assert not (isolated_cwd / "evil.pdf").exists() and not (isolated_cwd / "storage" / "evil.pdf").exists()


def test_resume_pointing_outside_the_users_folder_is_not_served_or_deleted(client, db, user, isolated_cwd):
    outside = isolated_cwd / "outside.pdf"
    outside.write_bytes(b"secret")
    app_id = make_application(db, user)
    resume = db.execute_returning(
        "INSERT INTO resumes(user_id, filename, filepath, file_type) VALUES(%s,%s,%s,%s) RETURNING id",
        (user, "x.pdf", str(outside), "pdf"),
    )
    db.execute("UPDATE applications SET resume_id=%s WHERE id=%s", (resume["id"], app_id))

    assert client.get(f"/api/applications/{app_id}/resume").status_code == 404
    assert client.delete(f"/api/applications/{app_id}").status_code == 204
    assert outside.read_bytes() == b"secret"  # the row is gone but a path outside storage is never unlinked


def test_resume_file_missing_on_disk(client, db, user):
    app_id = make_application(db, user)
    client.post(f"/api/applications/{app_id}/resume", files={"file": ("cv.pdf", b"x")})
    path = Path(db.fetch_one("SELECT filepath FROM resumes")["filepath"])
    path.unlink()
    response = client.get(f"/api/applications/{app_id}/resume")
    assert response.status_code == 404 and "missing" in response.json()["detail"]


def test_is_within_user_dir():
    assert user_storage.is_within_user_dir("storage/users/1/resumes/a.pdf", 1)
    assert not user_storage.is_within_user_dir("storage/users/1/resumes/a.pdf", 2)
    assert not user_storage.is_within_user_dir("storage/users/1/../2/a.pdf", 1)
    assert not user_storage.is_within_user_dir("storage/users/10/a.pdf", 1)  # prefix is not containment
    assert not user_storage.is_within_user_dir("bad\0path", 1)
    with pytest.raises(ValueError):
        user_storage.user_dir("../x")  # type: ignore[arg-type]


FULL_UPDATE = {
    "company": "Hacked", "job": "x", "status": "Rejected", "date_sent": None, "date_closed": None, "resume_id": None,
    "job_description": "", "skills_have": "", "skills_missing": "", "ats_score": None, "keyword_match": 0,
    "interest_level": 5, "interview": False, "interview_date": None, "interview_description": "", "notes": "",
    "job_url": "",
}

# --- every resource, every route: user B against user A's ids ----------------------------------


def test_cross_user_matrix(client, client_b, db, user, other_user, monkeypatch):
    """B calls every id-based route with A's ids: never a 2xx with data, and A's data is untouched."""
    monkeypatch.setattr(ats_service.deepseek_client, "generate_resume", lambda *a: {})
    monkeypatch.setattr(
        ats_service.deepseek_client, "generate_tailored_resume",
        lambda job, base, chars, adm, pdf_path: (Path(pdf_path).write_bytes(b"%PDF") and "", 80, []),
    )
    app_id = client.post("/api/applications", data={"company": "Secret Co", "job": "Dev"}).json()["id"]
    client.post(f"/api/applications/{app_id}/resume", files={"file": ("cv.pdf", b"%PDF-A")})
    job_id = client.post("/api/ats/generate", json={"job_description": "jd"}).json()["job_id"]
    deadline = time.monotonic() + 3
    while client.get(f"/api/ats/jobs/{job_id}").json()["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.02)
    draft_id = client.get(f"/api/ats/jobs/{job_id}").json()["draft_id"]
    assert draft_id
    db.execute(
        "INSERT INTO email_suggestions(user_id, message_id, subject, state) VALUES(%s,%s,%s,'pending')",
        (user, "<m>", "Subject"),
    )
    suggestion_id = db.fetch_one("SELECT id FROM email_suggestions")["id"]

    expected_404 = [
        ("get", f"/api/applications/{app_id}", None),
        ("put", f"/api/applications/{app_id}", FULL_UPDATE),
        ("get", f"/api/applications/{app_id}/resume", None),
        ("get", f"/api/ats/drafts/{draft_id}", None),
        ("get", f"/api/ats/drafts/{draft_id}/pdf", None),
        ("post", f"/api/ats/drafts/{draft_id}/chat", {"instruction": "hack"}),
        ("get", f"/api/ats/jobs/{job_id}", None),
        ("post", f"/api/ats/jobs/{job_id}/cancel", None),
        ("get", f"/api/inbox/jobs/{job_id}", None),
        ("post", f"/api/inbox/jobs/{job_id}/cancel", None),
        ("post", f"/api/inbox/suggestions/{suggestion_id}/accept", {}),
        ("post", f"/api/inbox/suggestions/{suggestion_id}/dismiss", None),
    ]
    for method, url, body in expected_404:
        response = getattr(client_b, method)(url, **({"json": body} if body is not None else {}))
        assert response.status_code == 404, (method, url, response.status_code, response.text)

    # No-ops that must not reveal or change anything.
    assert client_b.delete(f"/api/applications/{app_id}").status_code == 404
    assert client_b.post(f"/api/applications/{app_id}/resume", files={"file": ("x.pdf", b"B")}).status_code == 404
    assert client_b.delete(f"/api/ats/drafts/{draft_id}").status_code == 204

    # B's list-style endpoints are empty / only B's.
    assert client_b.get("/api/applications").json() == []
    assert client_b.get("/api/inbox/suggestions").json() == []
    assert client_b.get("/api/inbox/suggestions?view=history").json() == []
    assert client_b.get("/api/dashboard/overview").json()["kpis"]["total_applications"] == 0

    # A is intact.
    mine = client.get(f"/api/applications/{app_id}").json()
    assert mine["company"] == "Secret Co" and mine["status"] == "In Progress"
    assert client.get(f"/api/applications/{app_id}/resume").content == b"%PDF-A"
    assert client.get(f"/api/ats/drafts/{draft_id}").json()["messages"] == []
    assert db.fetch_one("SELECT state FROM email_suggestions")["state"] == "pending"


def test_session_of_a_deleted_user_stops_working(client, db, user):
    db.execute("DELETE FROM users WHERE id=%s", (user,))
    assert client.get("/api/auth/me").status_code == 401


def test_deleting_a_user_cascades_to_their_rows_only(db, user, other_user):
    make_application(db, user)
    make_application(db, other_user)
    auth_service.start_session(db, user)
    db.execute("DELETE FROM users WHERE id=%s", (user,))
    assert [row["user_id"] for row in db.fetch_all("SELECT user_id FROM applications")] == [other_user]
    assert db.fetch_one("SELECT COUNT(*) AS n FROM sessions")["n"] == 0


def test_sql_injection_attempts_are_inert(anon_client, client_b, db):
    payload = "' OR '1'='1' --"
    response = anon_client.post("/api/auth/login", json={"email": payload, "password": "x" * 12})
    assert response.status_code == 401
    created = client_b.post("/api/applications", data={"company": payload, "job": "'; DROP TABLE users; --"})
    assert created.status_code == 201
    assert client_b.get("/api/applications").json()[0]["company"] == payload
    assert db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] == 2


def test_change_password_signs_out_other_sessions_and_old_password_dies(api_app, user):
    with TestClient(api_app) as first, TestClient(api_app) as second:
        sign_in(first, "a@example.com", PASSWORD_A)
        sign_in(second, "a@example.com", PASSWORD_A)
        new = "brand new passphrase"
        assert first.post(
            "/api/auth/change-password", json={"current_password": PASSWORD_A, "new_password": new}
        ).status_code == 204
        assert first.get("/api/auth/me").status_code == 200
        assert second.get("/api/auth/me").status_code == 401
        fresh = TestClient(api_app)
        assert fresh.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD_A}).status_code == 401
        assert fresh.post("/api/auth/login", json={"email": "a@example.com", "password": new}).status_code == 200


def test_change_password_rejects_weak_new_password(client):
    response = client.post("/api/auth/change-password", json={"current_password": PASSWORD_A, "new_password": "short"})
    assert response.status_code == 400 and response.json() == {"detail": "weak_password"}


# --- jobs --------------------------------------------------------------------------------------


def test_old_finished_jobs_are_purged_but_running_ones_are_not():
    gate = job_runner.threading.Event()
    running = job_runner.start_job(gate.wait, owner=1)
    done = job_runner.start_job(lambda: 1, owner=1)
    time.sleep(0.2)
    long_ago = time.time() - job_runner.JOB_RETENTION_SECONDS - 10
    job_runner._jobs[running]["started_at"] = long_ago
    job_runner._jobs[done]["started_at"] = long_ago
    job_runner.start_job(lambda: 2, owner=1)  # starting a job triggers the purge
    assert job_runner.get_job(done, 1) is None
    assert job_runner.get_job(running, 1) is not None
    gate.set()


def test_job_that_finishes_after_a_timeout_keeps_the_timeout_outcome():
    gate = job_runner.threading.Event()
    job_id = job_runner.start_job(lambda: gate.wait() or "late", owner=1, time_limit=0.05)
    time.sleep(0.3)
    assert job_runner.get_job(job_id, 1)["status"] == "failed"
    gate.set()
    time.sleep(0.2)
    job = job_runner.get_job(job_id, 1)
    assert job["status"] == "failed" and "time limit" in job["error"]
    job_runner._expire_job(job_id, 1)  # expiring a finished job is a no-op
    job_runner._expire_job("unknown", 1)


def test_cancelling_a_finished_job_is_harmless():
    job_id = job_runner.start_job(lambda: "ok", owner=1)
    time.sleep(0.2)
    assert job_runner.cancel_job(job_id, 1) is True
    assert job_runner.get_job(job_id, 1)["status"] == "succeeded"


# --- inbox: the LLM output is untrusted ---------------------------------------------------------


@pytest.mark.parametrize(
    "result",
    [
        "not a dict",
        None,
        {"email_index": [0]},
        {"email_index": True},
        {"email_index": 99},
        {"email_index": -1},
    ],
)
def test_clean_result_drops_unmatchable_results(result):
    assert inbox_service._clean_result(result, [{}], {1}) is None


def test_clean_result_survives_unhashable_values_from_a_steered_llm():
    cleaned = inbox_service._clean_result(
        {
            "email_index": 0, "category": ["interview"], "application_id": [1], "suggested_status": {"x": 1},
            "company": {"a": 1}, "interview_date": ["2026-01-01"], "summary": "s" * 5000,
        },
        [{}],
        {1},
    )
    assert cleaned is not None
    fields = cleaned[1]
    assert fields["category"] == "other_update" and fields["application_id"] is None
    assert fields["suggested_status"] is None and fields["interview_date"] is None
    assert len(fields["summary"]) == 1000


def test_clean_result_rejects_booleans_and_foreign_ids_as_application_id():
    assert inbox_service._clean_result({"email_index": 0, "application_id": True}, [{}], {1})[1]["application_id"] is None
    assert inbox_service._clean_result({"email_index": 0, "application_id": 7}, [{}], {1})[1]["application_id"] is None
    assert inbox_service._clean_result({"email_index": 0, "application_id": 1}, [{}], {1})[1]["application_id"] == 1


def test_unrelated_email_flag_and_bad_dates():
    _, fields = inbox_service._clean_result(
        {"email_index": "0", "is_job_related": False, "interview_date": "not-a-date"}, [{}], set()
    )
    assert fields["category"] == "not_job_related" and fields["interview_date"] is None
    assert inbox_service._parse_date("2026-02-30") is None
    assert inbox_service._parse_date("2026-03-04T10:00:00") == "2026-03-04"


def test_sync_survives_a_malformed_classification_batch(db, user, monkeypatch):
    monkeypatch.setattr(
        inbox_service.gmail_client, "fetch_job_emails",
        lambda company_names, skip_message_ids: {
            "scanned": 1,
            "emails": [{"message_id": "<1>", "from": "a@b.c", "subject": "S", "received_at": None, "body": "b"}],
        },
    )
    monkeypatch.setattr(
        inbox_service.deepseek_client, "classify_emails",
        lambda *a: ["junk", {"email_index": 0, "category": ["x"], "application_id": [3]}],
    )
    result = inbox_service.sync_inbox(db, user)
    assert result["new_suggestions"] == 1


def test_classify_emails_ignores_a_non_list_results_value(monkeypatch):
    from ai import deepseek_client

    monkeypatch.setattr(deepseek_client, "_request_json", lambda messages: {"results": {"oops": 1}})
    email = {"from": "a", "subject": "s", "received_at": None, "body": "b"}
    assert deepseek_client.classify_emails([email], [], ["Pending"]) == []


def test_accept_with_create_new_and_interview_date(db, user):
    db.execute(
        "INSERT INTO email_suggestions(user_id, message_id, subject, company, job, suggested_status, interview_date, state)"
        " VALUES(%s,'<n>','Invite','Globex','QA','Interview','2026-05-01','pending')",
        (user,),
    )
    suggestion_id = db.fetch_one("SELECT id FROM email_suggestions")["id"]
    app_id = inbox_service.accept_suggestion(db, user, suggestion_id, create_new=True)
    created = db.fetch_one("SELECT company, interview, status FROM applications WHERE id=%s", (app_id,))
    assert created["company"] == "Globex" and created["status"] == "Interview"
    assert created["interview"] in (1, True)
    with pytest.raises(ValueError):
        inbox_service.accept_suggestion(db, user, suggestion_id)  # already handled


# --- prompts / profile / storage edge cases ------------------------------------------------------


def test_prompts_file_that_is_not_an_object_is_ignored(isolated_cwd):
    from ai import prompts

    path = isolated_cwd / "storage" / "prompts.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert prompts._load_overrides(str(path)) == {}
    path.write_text('"just a string"', encoding="utf-8")
    assert prompts._load_overrides(str(path)) == {}


def test_prompts_for_one_user_never_leak_into_another_users_render(isolated_cwd):
    from ai import prompts

    mine, theirs = isolated_cwd / "a.json", isolated_cwd / "b.json"
    prompts.save_prompts({"fix_latex": "MINE {x}"}, str(mine))
    with prompts.use_prompts_path(str(theirs)):
        assert "MINE" not in prompts.render_system_prompt("fix_latex")
    with prompts.use_prompts_path(str(mine)):
        assert prompts.render_system_prompt("fix_latex").startswith("MINE")
    assert "MINE" not in prompts.render_system_prompt("fix_latex")  # nothing bound: defaults


def test_profile_file_errors_are_reported(db, user, isolated_cwd):
    path = user_storage.profile_path(user)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(profile_service.ProfileError):
        profile_service.get_sections(db, user)
    path.write_text("[1]", encoding="utf-8")
    with pytest.raises(profile_service.ProfileError, match="JSON object"):
        profile_service.get_sections(db, user)


def test_profile_import_converts_languages_and_loose_values(db, user):
    path = user_storage.profile_path(user)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "languages": [{"language": "English", "level": "C1"}, {"level": "x"}, "junk"],
                "tagline": "hi",
                "custom": {"a": 1},
            }
        ),
        encoding="utf-8",
    )
    profile = profile_service.load_profile(db, user)
    assert profile["languages"] == [{"language": "English", "level": "C1"}]
    assert profile["other"] == {"tagline": "hi"} and profile["custom"] == {"a": 1}


def test_profile_api_reports_missing_profile_as_500(client):
    assert client.get("/api/profile").status_code == 500
    assert client.get("/api/profile/sections").status_code == 500


def test_profile_full_name_is_empty_without_a_profile(db, user):
    assert profile_service.full_name(db, user) == ""


# --- seed script -----------------------------------------------------------------------------------


def test_seed_only_touches_the_chosen_account(db, user, other_user):
    make_application(db, other_user, company="Keep Me")
    seed_mock_data.seed(db, user, count=5, reset=True)
    assert db.fetch_one("SELECT COUNT(*) AS n FROM applications WHERE user_id=%s", (user,))["n"] == 5
    assert [r["company"] for r in db.fetch_all("SELECT company FROM applications WHERE user_id=%s", (other_user,))] == [
        "Keep Me"
    ]
    seed_mock_data.seed(db, user, count=2, reset=True)  # reset removes only this user's mock rows
    assert db.fetch_one("SELECT COUNT(*) AS n FROM applications WHERE user_id=%s", (user,))["n"] == 2
    assert db.fetch_one("SELECT COUNT(*) AS n FROM applications WHERE user_id IS NULL")["n"] == 0


def test_seed_cli_requires_a_registered_account(db, user, monkeypatch):
    monkeypatch.setattr(seed_mock_data, "Database", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(sys, "argv", ["seed", "--user-email", "nobody@example.com"])
    with pytest.raises(SystemExit) as exit_info:
        seed_mock_data.main()
    assert "register it first" in str(exit_info.value)

    monkeypatch.setattr(sys, "argv", ["seed", "--user-email", "A@example.com", "--count", "3"])
    seed_mock_data.main()
    assert db.fetch_one("SELECT COUNT(*) AS n FROM applications WHERE user_id=%s", (user,))["n"] == 3


def test_seed_cli_refuses_to_run_without_an_email():
    result = subprocess.run(
        [sys.executable, "-m", "Database.seed_mock_data"], cwd=REPO_ROOT, capture_output=True, text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode != 0 and "--user-email" in result.stderr


# --- database layer ----------------------------------------------------------------------------------


class _Recorder:
    """Stand-in for a PostgreSQL ``Database`` that records the DDL ``ensure_schema`` would send."""

    def __init__(self):
        self.statements = []

    def execute(self, sql, params=None):
        self.statements.append(" ".join(sql.split()))


def test_postgres_migration_statements_are_idempotent():
    """Not a real PostgreSQL run: checks the DDL text is re-runnable and adds user_id everywhere."""
    database = Database.__new__(Database)
    database.use_sqlite = False
    recorder = _Recorder()
    database.execute = recorder.execute  # type: ignore[method-assign]
    database.ensure_schema()

    for statement in recorder.statements:
        if statement.startswith("CREATE TABLE") or (statement.startswith("CREATE") and "INDEX" in statement) or (statement.startswith("ALTER TABLE") and "ADD COLUMN" in statement):
            assert "IF NOT EXISTS" in statement, statement
    for table in ("profile", "resumes", "applications", "resume_drafts", "email_suggestions"):
        assert any(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS user_id" in s for s in recorder.statements), table
        assert any(f"idx_{table}_user ON {table}(user_id)" in s for s in recorder.statements), table
    assert any("idx_profile_user_unique" in s for s in recorder.statements)
    users_at = next(i for i, s in enumerate(recorder.statements) if "CREATE TABLE IF NOT EXISTS users" in s)
    first_fk = next(i for i, s in enumerate(recorder.statements) if "REFERENCES users" in s)
    assert users_at <= first_fk  # the referenced table exists before anything points at it


def test_sqlite_execute_variants_and_closed_connection(db):
    assert db.execute("UPDATE users SET display_name=display_name") == 0  # rowcount on SQLite
    assert db.fetch_one("SELECT 1 AS x WHERE 1=0") is None
    assert db.execute_returning("INSERT INTO users(email, password_hash) VALUES(%s,%s) RETURNING id", ("z@x.com", "h"))
    assert db.fetch_all("SELECT email FROM users WHERE email=%s", ("z@x.com",)) == [{"email": "z@x.com"}]
    assert db._normalize_row(None) is None
    assert db._normalize_row(("tuple",)) == ("tuple",)
    assert Database._sqlite_compatible_sql(None) is None


def test_postgres_paths_fetch_one_execute_and_returning():
    database = Database.__new__(Database)
    database.use_sqlite = False
    database.connection = MagicMock()
    cursor = database.connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {"id": 7}

    assert database.execute("UPDATE x SET y=1") is None
    assert database.execute_returning("INSERT ... RETURNING id") == {"id": 7}
    assert database.fetch_one("SELECT 1") == {"id": 7}
    assert database.connection.commit.call_count == 2  # execute + execute_returning, not the read
    database.close()
    database.connection.close.assert_called_once()


def test_unique_email_is_enforced_by_the_database(db):
    db.execute("INSERT INTO users(email, password_hash) VALUES(%s,%s)", ("u@x.com", "h"))
    with pytest.raises(INTEGRITY_ERRORS):
        db.execute("INSERT INTO users(email, password_hash) VALUES(%s,%s)", ("u@x.com", "h"))


def test_one_profile_row_per_user(db, user, other_user):
    profile_service.save_sections(db, user, [{"id": "a", "title": "A", "fields": []}])
    profile_service.save_sections(db, user, [{"id": "b", "title": "B", "fields": []}])
    profile_service.save_sections(db, other_user, [{"id": "c", "title": "C", "fields": []}])
    assert db.fetch_one("SELECT COUNT(*) AS n FROM profile")["n"] == 2
    assert profile_service.get_sections(db, user)[0]["id"] == "b"
    assert profile_service.get_sections(db, other_user)[0]["id"] == "c"


# --- get_db wiring ---------------------------------------------------------------------------------------


def test_get_db_connects_once_and_finishes_interrupted_adoption(db, monkeypatch):
    first = auth_service.register(db, "owner@example.com", PASSWORD_A)["id"]
    db.execute("INSERT INTO applications(company, job) VALUES('Orphan','x')")
    created = []

    def factory():
        created.append(1)
        return db

    monkeypatch.setattr(deps, "Database", factory)
    monkeypatch.setattr(deps, "_db_instance", None)
    assert deps.get_db() is db and deps.get_db() is db
    assert created == [1]
    assert db.fetch_one("SELECT user_id FROM applications")["user_id"] == first
    monkeypatch.setattr(deps, "_db_instance", None)


def test_adoption_skips_rows_whose_files_are_outside_legacy_storage(db, isolated_cwd):
    outside = isolated_cwd / "elsewhere.pdf"
    outside.write_bytes(b"keep")
    db.execute("INSERT INTO resumes(filename, filepath, file_type) VALUES('e.pdf', %s, 'pdf')", (str(outside),))
    owner = auth_service.register(db, "owner@example.com", PASSWORD_A)["id"]
    assert outside.read_bytes() == b"keep"  # never moved into a user's folder
    assert db.fetch_one("SELECT filepath FROM resumes")["filepath"] == str(outside)
    assert db.fetch_one("SELECT user_id FROM resumes")["user_id"] == owner


def test_ats_service_contact_details_without_profile(db, user):
    assert ats_service._load_personal_information(db, user) == {}
