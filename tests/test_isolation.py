"""User A must not see or change anything of user B, and vice versa (every resource)."""

import time

import pytest

from backend.app.services import ats_service, inbox_service
from tests.conftest import make_application


def _wait(client, url, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(url).json()
        if body["status"] != "running":
            return body
        time.sleep(0.02)
    return body


def _create_app(client, company="Acme", job="Dev", **extra):
    response = client.post("/api/applications", data={"company": company, "job": job, **extra})
    assert response.status_code == 201
    return response.json()


# --- applications / resumes --------------------------------------------------


def test_applications_are_private(client, client_b):
    mine = _create_app(client, "Mine")
    theirs = _create_app(client_b, "Theirs")

    assert [a["company"] for a in client.get("/api/applications").json()] == ["Mine"]
    assert [a["company"] for a in client_b.get("/api/applications").json()] == ["Theirs"]

    assert client_b.get(f"/api/applications/{mine['id']}").status_code == 404
    assert client_b.put(f"/api/applications/{mine['id']}", json={**mine, "company": "Hacked"}).status_code == 404
    assert client_b.delete(f"/api/applications/{mine['id']}").status_code == 404
    assert client_b.get(f"/api/applications/{mine['id']}/resume").status_code == 404

    unchanged = client.get(f"/api/applications/{mine['id']}").json()
    assert unchanged["company"] == "Mine"
    assert client.get(f"/api/applications/{theirs['id']}").status_code == 404


def test_resume_files_are_private(client, client_b, isolated_cwd, user, other_user):
    mine = _create_app(client)
    upload = client.post(
        f"/api/applications/{mine['id']}/resume", files={"file": ("cv.pdf", b"%PDF-A", "application/pdf")}
    )
    assert upload.status_code == 200
    stored = isolated_cwd / upload.json()["resume_filepath"]
    assert stored.parent == isolated_cwd / "storage" / "users" / str(user) / "resumes"

    # B cannot download it, nor attach a file to A's application.
    assert client_b.get(f"/api/applications/{mine['id']}/resume").status_code == 404
    attempt = client_b.post(f"/api/applications/{mine['id']}/resume", files={"file": ("x.pdf", b"evil")})
    assert attempt.status_code == 404
    assert client.get(f"/api/applications/{mine['id']}/resume").content == b"%PDF-A"
    assert not (isolated_cwd / "storage" / "users" / str(other_user)).exists()


def test_cannot_link_another_users_resume_through_resume_id(client, client_b):
    mine = _create_app(client)
    resume_id = client.post(
        f"/api/applications/{mine['id']}/resume", files={"file": ("cv.pdf", b"%PDF-secret")}
    ).json()["resume_id"]

    theirs = _create_app(client_b)
    response = client_b.put(f"/api/applications/{theirs['id']}", json={**theirs, "resume_id": resume_id})
    assert response.status_code == 404
    assert client_b.get(f"/api/applications/{theirs['id']}/resume").status_code == 404


def test_deleting_my_application_keeps_other_users_resume(client, client_b, isolated_cwd):
    mine = _create_app(client)
    stored = client.post(
        f"/api/applications/{mine['id']}/resume", files={"file": ("cv.pdf", b"%PDF-A")}
    ).json()["resume_filepath"]
    theirs = _create_app(client_b)

    assert client_b.delete(f"/api/applications/{mine['id']}").status_code == 404
    assert (isolated_cwd / stored).exists()
    assert client_b.delete(f"/api/applications/{theirs['id']}").status_code == 204
    assert (isolated_cwd / stored).exists()


def test_analyze_uses_only_my_knowledge_base(client, client_b, monkeypatch):
    from backend.app.services import application_assistant

    client.put("/api/ats/documents", json={"base_document": "A-tex", "characteristics_document": "A-skills"})
    seen = []
    monkeypatch.setattr(
        application_assistant.deepseek_client, "analyze_application",
        lambda posting, url, cv, statuses: seen.append(cv) or {"company": "X"},
    )
    assert client_b.post("/api/applications/analyze", data={"job_description": "job"}).status_code == 200
    assert "A-skills" not in seen[0] and "A-tex" not in seen[0]
    assert client.post("/api/applications/analyze", data={"job_description": "job"}).status_code == 200
    assert "A-skills" in seen[1]


# --- dashboard / profile -----------------------------------------------------


def test_dashboard_counts_only_my_applications(client, client_b):
    _create_app(client, ats_score="90")
    _create_app(client, ats_score="70")
    _create_app(client_b, ats_score="10")

    mine = client.get("/api/dashboard/overview").json()["kpis"]
    theirs = client_b.get("/api/dashboard/overview").json()["kpis"]
    assert mine["total_applications"] == 2 and mine["avg_ats_score"] == 80.0
    assert theirs["total_applications"] == 1 and theirs["avg_ats_score"] == 10.0


def test_profiles_are_separate(client, client_b, example_profile):
    document = client.get("/api/profile/sections").json()
    document["sections"][0]["fields"][0]["value"] = "Alice A"
    assert client.put("/api/profile/sections", json=document).status_code == 200

    assert client.get("/api/profile").json()["personal_information"]["full_name"] == "Alice A"
    assert client_b.get("/api/profile").json()["personal_information"]["full_name"] == ""

    other = client_b.get("/api/profile/sections").json()
    other["sections"][0]["fields"][0]["value"] = "Bob B"
    client_b.put("/api/profile/sections", json=other)
    assert client.get("/api/profile").json()["personal_information"]["full_name"] == "Alice A"
    assert client_b.get("/api/profile").json()["personal_information"]["full_name"] == "Bob B"


def test_profile_import_file_belongs_to_one_user(db, user, other_user, isolated_cwd, example_profile):
    from backend.app.services import profile_service

    folder = isolated_cwd / "storage" / "users" / str(user)
    folder.mkdir(parents=True)
    (folder / "profile.json").write_text('{"personal_information": {"full_name": "Only A"}}', encoding="utf-8")
    assert profile_service.full_name(db, user) == "Only A"
    assert profile_service.full_name(db, other_user) == ""


# --- ats: documents, prompts, drafts -------------------------------------------


def test_documents_and_prompts_are_separate(client, client_b, isolated_cwd, user):
    client.put("/api/ats/documents", json={"base_document": "A-tex", "characteristics_document": "A-md"})
    assert client_b.get("/api/ats/documents").json() == {"base_document": "", "characteristics_document": ""}
    assert (isolated_cwd / "storage" / "users" / str(user) / "base_document.tex").read_text() == "A-tex"

    client.put("/api/ats/prompts", json={"prompts": {"fix_latex": "A's prompt"}})
    assert next(p for p in client.get("/api/ats/prompts").json() if p["key"] == "fix_latex")["is_custom"] is True
    assert next(p for p in client_b.get("/api/ats/prompts").json() if p["key"] == "fix_latex")["is_custom"] is False


def test_base_document_preview_is_per_user(client, client_b, monkeypatch):
    def fake_compile(source, path):
        with open(path, "wb") as handle:
            handle.write(source.encode())
        return path

    monkeypatch.setattr(ats_service, "compile_latex", fake_compile)
    client.post("/api/ats/documents/base/preview", json={"source": "A-preview"})
    assert client.get("/api/ats/documents/base/preview.pdf").content == b"A-preview"
    assert client_b.get("/api/ats/documents/base/preview.pdf").status_code == 404


@pytest.fixture
def fake_pipelines(monkeypatch):
    def generate_tailored_resume(job, base, chars, admissibility, pdf_path):
        with open(pdf_path, "wb") as handle:
            handle.write(b"%PDF-" + job.encode())
        return "\\latex", 85.0, ["python"]

    monkeypatch.setattr(ats_service.deepseek_client, "generate_resume", lambda *a: {"company": "Acme Corp"})
    monkeypatch.setattr(ats_service.deepseek_client, "generate_tailored_resume", generate_tailored_resume)
    monkeypatch.setattr(ats_service.deepseek_client, "refine_resume", lambda resume, *a: (resume, "ok"))
    monkeypatch.setattr(
        ats_service.deepseek_client, "refine_tailored_resume",
        lambda latex, instruction, *a: (latex, f"Did: {instruction}", 90, []),
    )


def _generate(client, job="job A"):
    job_id = client.post("/api/ats/generate", json={"job_description": job}).json()["job_id"]
    status = _wait(client, f"/api/ats/jobs/{job_id}")
    assert status["status"] == "succeeded", status
    return status["draft_id"]


def test_drafts_are_private(client, client_b, fake_pipelines):
    draft_id = _generate(client)

    assert client_b.get(f"/api/ats/drafts/{draft_id}").status_code == 404
    assert client_b.get(f"/api/ats/drafts/{draft_id}/pdf").status_code == 404
    assert client_b.post(f"/api/ats/drafts/{draft_id}/chat", json={"instruction": "change it"}).status_code == 404
    assert client_b.delete(f"/api/ats/drafts/{draft_id}").status_code == 204  # idempotent, but a no-op for B

    draft = client.get(f"/api/ats/drafts/{draft_id}").json()
    assert draft["messages"] == []  # B's chat attempt left no message behind
    assert client.get(f"/api/ats/drafts/{draft_id}/pdf").content == b"%PDF-job A"


def test_cannot_discard_another_users_draft_through_generate(client, client_b, fake_pipelines):
    draft_id = _generate(client)
    job_id = client_b.post(
        "/api/ats/generate", json={"job_description": "job B", "discard_draft_id": draft_id}
    ).json()["job_id"]
    assert _wait(client_b, f"/api/ats/jobs/{job_id}")["status"] == "succeeded"
    assert client.get(f"/api/ats/drafts/{draft_id}").status_code == 200


def test_draft_chat_stays_with_its_owner(client, client_b, fake_pipelines):
    draft_id = _generate(client)
    job_id = client.post(f"/api/ats/drafts/{draft_id}/chat", json={"instruction": "shorter"}).json()["job_id"]
    assert _wait(client, f"/api/ats/jobs/{job_id}")["status"] == "succeeded"
    assert [m["content"] for m in client.get(f"/api/ats/drafts/{draft_id}").json()["messages"]] == [
        "shorter", "Did: shorter",
    ]
    assert client_b.get(f"/api/ats/drafts/{draft_id}").status_code == 404


def test_each_user_gets_their_own_pdf_folder(client, client_b, fake_pipelines, isolated_cwd, user, other_user):
    a = _generate(client, "job A")
    b = _generate(client_b, "job B")
    assert client.get(f"/api/ats/drafts/{a}/pdf").content == b"%PDF-job A"
    assert client_b.get(f"/api/ats/drafts/{b}/pdf").content == b"%PDF-job B"
    assert list((isolated_cwd / "storage" / "users" / str(user) / "resumes").glob("draft_*.pdf"))
    assert list((isolated_cwd / "storage" / "users" / str(other_user) / "resumes").glob("draft_*.pdf"))


def test_pdf_outside_the_users_folder_is_not_served(client, db, user, isolated_cwd):
    """Defence in depth: even a tampered ``pdf_path`` cannot expose files outside the user's folder."""
    secret = isolated_cwd / "storage" / "profile.example.json"
    secret.write_text("{}")
    row = db.execute_returning(
        "INSERT INTO resume_drafts(user_id, job_description, resume_json, pdf_path) VALUES(%s,%s,%s,%s) RETURNING id",
        (user, "job", "{}", str(secret)),
    )
    assert client.get(f"/api/ats/drafts/{row['id']}/pdf").status_code == 404


def test_custom_prompts_reach_only_their_owners_jobs(client, client_b, fake_pipelines, monkeypatch):
    from ai import prompts

    seen = {}

    def spy(resume_job, base, chars, admissibility, pdf_path, _tag=None):
        seen.setdefault("who", []).append(prompts.render_system_prompt("fix_latex"))
        with open(pdf_path, "wb") as handle:
            handle.write(b"%PDF")
        return "\\latex", 80.0, []

    monkeypatch.setattr(ats_service.deepseek_client, "generate_tailored_resume", spy)
    client.put("/api/ats/prompts", json={"prompts": {"fix_latex": "A-ONLY-PROMPT"}})
    _generate(client)
    _generate(client_b)
    assert "A-ONLY-PROMPT" in seen["who"][0]
    assert "A-ONLY-PROMPT" not in seen["who"][1]


# --- inbox ---------------------------------------------------------------------


def _suggestion(db, user, message_id="<m>", application_id=None):
    db.execute(
        "INSERT INTO email_suggestions(user_id, message_id, subject, category, application_id, company, job, "
        "suggested_status, summary) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (user, message_id, "Interview", "interview", application_id, "Globex", "Dev", "Interview", "Call"),
    )
    return db.fetch_one("SELECT id FROM email_suggestions WHERE message_id=%s", (message_id,))["id"]


def test_suggestions_are_private(client, client_b, db, user, other_user):
    suggestion_id = _suggestion(db, user)

    assert len(client.get("/api/inbox/suggestions").json()) == 1
    assert client_b.get("/api/inbox/suggestions").json() == []
    assert client_b.post(f"/api/inbox/suggestions/{suggestion_id}/accept", json={}).status_code == 404
    assert client_b.post(f"/api/inbox/suggestions/{suggestion_id}/dismiss").status_code == 404
    assert db.fetch_one("SELECT state FROM email_suggestions")["state"] == "pending"
    assert client_b.get("/api/applications").json() == []


def test_accepting_cannot_touch_another_users_application(client, client_b, db, user, other_user):
    victim = make_application(db, user, notes="orig")
    mine = _suggestion(db, other_user, "<b>")

    response = client_b.post(f"/api/inbox/suggestions/{mine}/accept", json={"application_id": victim})
    assert response.status_code == 404
    assert client.get(f"/api/applications/{victim}").json()["notes"] == "orig"
    assert db.fetch_one("SELECT state FROM email_suggestions")["state"] == "pending"


def test_suggestion_join_does_not_leak_other_users_application_fields(db, user, other_user):
    victim = make_application(db, user, company="Secret Corp")
    _suggestion(db, other_user, "<x>", application_id=victim)
    row = inbox_service.list_suggestions(db, other_user, "pending")[0]
    assert row["app_company"] is None


def test_gmail_belongs_to_the_mailbox_owner_only(client, client_b, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "owner@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    assert client.get("/api/inbox/status").json()["configured"] is True
    other = client_b.get("/api/inbox/status").json()
    assert other["configured"] is False and other["address"] == ""
    assert client_b.post("/api/inbox/sync").status_code == 400

    monkeypatch.setenv("GMAIL_OWNER_EMAIL", "B@example.com")
    assert client_b.get("/api/inbox/status").json()["configured"] is True
    assert client.get("/api/inbox/status").json()["configured"] is False


def test_sync_stores_suggestions_for_the_syncing_user_only(client, client_b, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "owner@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    monkeypatch.setattr(
        inbox_service.gmail_client, "fetch_job_emails",
        lambda company_names, skip_message_ids: {
            "scanned": 1,
            "emails": [{"message_id": "<1>", "from": "hr@x.com", "subject": "Hi", "received_at": None, "body": "b"}],
        },
    )
    monkeypatch.setattr(
        inbox_service.deepseek_client, "classify_emails",
        lambda *a: [{"email_index": 0, "category": "interview", "summary": "s"}],
    )
    job_id = client.post("/api/inbox/sync").json()["job_id"]
    assert _wait(client, f"/api/inbox/jobs/{job_id}")["status"] == "succeeded"
    assert len(client.get("/api/inbox/suggestions").json()) == 1
    assert client_b.get("/api/inbox/suggestions").json() == []
