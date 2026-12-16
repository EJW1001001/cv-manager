"""HTTP-level tests with FastAPI's TestClient (database = temp SQLite, externals mocked)."""

import time

import pytest

from ai.deepseek_client import DeepSeekError
from ai.latex_compiler import LatexCompileError
from backend.app.services import application_assistant, ats_service, inbox_service, job_runner
from tests.conftest import make_application


def _wait(client, url, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(url).json()
        if body["status"] != "running":
            return body
        time.sleep(0.02)
    return body


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# --- applications ------------------------------------------------------------


def test_application_crud_flow(client):
    response = client.post("/api/applications", data={"company": "Acme", "job": "Intern", "ats_score": "70"})
    assert response.status_code == 201
    created = response.json()
    assert created["ats_score"] == 70 and created["resume_id"] is None

    assert [app["company"] for app in client.get("/api/applications").json()] == ["Acme"]

    update = {**created, "status": "Interview", "notes": "2026-10-01"}
    response = client.put(f"/api/applications/{created['id']}", json=update)
    assert response.status_code == 200
    # Regression: a note that looks like a date used to be returned as a date and fail validation.
    assert response.json()["notes"] == "2026-10-01"

    assert client.delete(f"/api/applications/{created['id']}").status_code == 204
    assert client.get(f"/api/applications/{created['id']}").status_code == 404
    assert client.delete(f"/api/applications/{created['id']}").status_code == 404


def test_create_requires_company_and_job(client):
    assert client.post("/api/applications", data={"company": "Acme"}).status_code == 422


def test_resume_upload_and_download(client):
    created = client.post("/api/applications", data={"company": "Acme", "job": "Intern"}).json()
    assert client.get(f"/api/applications/{created['id']}/resume").status_code == 404

    response = client.post(
        f"/api/applications/{created['id']}/resume", files={"file": ("cv.pdf", b"%PDF-1.4 fake", "application/pdf")}
    )
    assert response.status_code == 200 and response.json()["resume_filename"] == "cv.pdf"

    download = client.get(f"/api/applications/{created['id']}/resume")
    assert download.status_code == 200 and download.content == b"%PDF-1.4 fake"
    assert "inline" in download.headers["content-disposition"]


def test_upload_resume_unknown_application(client):
    response = client.post("/api/applications/999/resume", files={"file": ("cv.pdf", b"x")})
    assert response.status_code == 404


def test_analyze_maps_errors(client, monkeypatch):
    assert client.post("/api/applications/analyze", data={"job_description": ""}).status_code == 400

    def fail(*args):
        raise DeepSeekError("DeepSeek is down")

    monkeypatch.setattr(application_assistant.deepseek_client, "analyze_application", fail)
    response = client.post("/api/applications/analyze", data={"job_description": "Job"})
    assert response.status_code == 502 and response.json()["detail"] == "DeepSeek is down"


def test_analyze_success_with_cv(client, monkeypatch):
    monkeypatch.setattr(
        application_assistant.deepseek_client, "analyze_application",
        lambda posting, url, cv, statuses: {"company": "Acme", "job_title": "Intern", "ats_score": 80},
    )
    response = client.post(
        "/api/applications/analyze",
        data={"job_description": "Job", "job_url": "https://x.test"},
        files={"file": ("cv.txt", b"Python", "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["cv_source"] == "uploaded_cv" and response.json()["ats_score"] == 80


# --- dashboard / profile -----------------------------------------------------


def test_dashboard_overview(client, db, user):
    make_application(db, user, ats_score=90)
    body = client.get("/api/dashboard/overview").json()
    assert body["kpis"]["total_applications"] == 1 and body["kpis"]["avg_ats_score"] == 90.0


def test_profile_falls_back_to_example(client, example_profile):
    response = client.get("/api/profile")
    assert response.status_code == 200
    assert response.json()["personal_information"]["full_name"] == ""


def test_profile_missing_is_a_clear_error(client):
    response = client.get("/api/profile")
    assert response.status_code == 500
    assert "profile.example.json" in response.json()["detail"]


def test_profile_sections_can_be_edited(client, fake_profile):
    document = client.get("/api/profile/sections").json()
    document["sections"][0]["fields"][0]["value"] = "John Roe"
    assert client.put("/api/profile/sections", json=document).status_code == 200
    assert client.get("/api/profile/sections").json() == document
    assert client.get("/api/profile").json()["personal_information"]["full_name"] == "John Roe"


def test_profile_rejects_wiping_or_duplicate_fields(client):
    assert client.put("/api/profile/sections", json={"sections": []}).status_code == 422
    field = {"id": "a", "label": "A", "value": ""}
    section = {"id": "s", "title": "S", "fields": [field, field]}
    assert client.put("/api/profile/sections", json={"sections": [section]}).status_code == 422


# --- ats ---------------------------------------------------------------------


def test_documents_and_prompts(client):
    client.put("/api/ats/documents", json={"base_document": "\\doc", "characteristics_document": "# c"})
    assert client.get("/api/ats/documents").json()["characteristics_document"] == "# c"

    prompts = client.get("/api/ats/prompts").json()
    assert {"generate_latex", "classify_emails"} <= {item["key"] for item in prompts}
    assert client.put("/api/ats/prompts", json={"prompts": {"bogus": "x"}}).status_code == 400
    saved = client.put("/api/ats/prompts", json={"prompts": {"fix_latex": "Custom"}}).json()
    assert next(item for item in saved if item["key"] == "fix_latex")["is_custom"] is True


def test_base_document_preview(client, monkeypatch, isolated_cwd):
    assert client.get("/api/ats/documents/base/preview.pdf").status_code == 404

    def fake_compile(source, path):
        if "bad" in source:
            raise LatexCompileError("! Missing $ inserted")
        (isolated_cwd / path).parent.mkdir(parents=True, exist_ok=True)
        (isolated_cwd / path).write_bytes(b"%PDF")
        return path

    monkeypatch.setattr(ats_service, "compile_latex", fake_compile)
    bad = client.post("/api/ats/documents/base/preview", json={"source": "bad"})
    assert bad.status_code == 400 and "Missing" in bad.json()["detail"]
    assert client.post("/api/ats/documents/base/preview", json={"source": "ok"}).json() == {"ok": True}
    assert client.get("/api/ats/documents/base/preview.pdf").content == b"%PDF"


def test_generate_validation(client):
    assert client.post("/api/ats/generate", json={"job_description": "   "}).status_code == 400
    assert client.post("/api/ats/generate", json={"job_description": "x", "admissibility_percent": 150}).status_code == 422


@pytest.fixture
def fake_pipelines(monkeypatch, isolated_cwd):
    def generate_tailored_resume(job, base, chars, admissibility, pdf_path):
        (isolated_cwd / pdf_path).write_bytes(b"%PDF-draft")
        return "\\latex", 85.0, ["python"]

    monkeypatch.setattr(ats_service.deepseek_client, "generate_resume", lambda *a: {"company": "Acme Corp"})
    monkeypatch.setattr(ats_service.deepseek_client, "generate_tailored_resume", generate_tailored_resume)
    monkeypatch.setattr(
        ats_service.deepseek_client, "refine_resume", lambda resume, *a: (resume, "ok")
    )
    monkeypatch.setattr(
        ats_service.deepseek_client, "refine_tailored_resume",
        lambda latex, instruction, *a: (latex, f"Did: {instruction}", 90, []),
    )


def test_generate_poll_chat_and_download(client, fake_pipelines, fake_profile):
    job_id = client.post("/api/ats/generate", json={"job_description": "Backend job"}).json()["job_id"]
    status = _wait(client, f"/api/ats/jobs/{job_id}")
    assert status["status"] == "succeeded", status
    draft_id = status["draft_id"]

    draft = client.get(f"/api/ats/drafts/{draft_id}").json()
    assert draft["ats_score"] == 85 and draft["resume_latex"] == "\\latex"

    pdf = client.get(f"/api/ats/drafts/{draft_id}/pdf")
    assert pdf.content == b"%PDF-draft"
    # The download name comes from the profile, not a hard-coded person.
    assert "Jane%20Doe%20CV.pdf" in pdf.headers["content-disposition"] or "Jane Doe CV.pdf" in pdf.headers[
        "content-disposition"
    ]
    assert client.get(f"/api/ats/drafts/{draft_id}/docx").status_code in (404, 405)

    assert client.post(f"/api/ats/drafts/{draft_id}/chat", json={"instruction": " "}).status_code == 400
    chat_job = client.post(f"/api/ats/drafts/{draft_id}/chat", json={"instruction": "shorter"}).json()["job_id"]
    assert _wait(client, f"/api/ats/jobs/{chat_job}")["status"] == "succeeded"
    messages = client.get(f"/api/ats/drafts/{draft_id}").json()["messages"]
    assert [m["content"] for m in messages] == ["shorter", "Did: shorter"]

    assert client.delete(f"/api/ats/drafts/{draft_id}").status_code == 204
    assert client.get(f"/api/ats/drafts/{draft_id}").status_code == 404


def test_pdf_name_without_profile(client, fake_pipelines):
    job_id = client.post("/api/ats/generate", json={"job_description": "job"}).json()["job_id"]
    draft_id = _wait(client, f"/api/ats/jobs/{job_id}")["draft_id"]
    assert "Resume.pdf" in client.get(f"/api/ats/drafts/{draft_id}/pdf").headers["content-disposition"]


def test_failed_job_reports_error(client, monkeypatch):
    def fail(*args):
        raise DeepSeekError("No balance")

    monkeypatch.setattr(ats_service.deepseek_client, "generate_resume", fail)
    monkeypatch.setattr(ats_service.deepseek_client, "generate_tailored_resume", fail)
    job_id = client.post("/api/ats/generate", json={"job_description": "job"}).json()["job_id"]
    status = _wait(client, f"/api/ats/jobs/{job_id}")
    assert status["status"] == "failed" and status["error"] == "No balance"


def test_unknown_job_and_draft(client):
    assert client.get("/api/ats/jobs/nope").status_code == 404
    assert client.post("/api/ats/jobs/nope/cancel").status_code == 404
    assert client.get("/api/ats/drafts/1").status_code == 404
    assert client.post("/api/ats/drafts/1/chat", json={"instruction": "x"}).status_code == 404
    assert client.get("/api/ats/drafts/1/pdf").status_code == 404


def test_cancel_job(client, user):
    job_id = job_runner.start_job(lambda: time.sleep(0.2), owner=user)
    assert client.post(f"/api/ats/jobs/{job_id}/cancel").status_code == 204
    assert client.get(f"/api/ats/jobs/{job_id}").json()["status"] == "cancelled"


# --- inbox -------------------------------------------------------------------


def test_inbox_status_and_unconfigured_sync(client):
    assert client.get("/api/inbox/status").json() == {"configured": False, "address": "", "lookback_days": 14}
    assert client.post("/api/inbox/sync").status_code == 400


def test_inbox_sync_and_review(client, db, user, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    app_id = make_application(db, user)
    monkeypatch.setattr(
        inbox_service.gmail_client, "fetch_job_emails",
        lambda company_names, skip_message_ids: {
            "scanned": 1,
            "emails": [{"message_id": "<1>", "from": "hr@acme.com", "subject": "Offer", "received_at": None,
                        "body": "Congrats"}],
        },
    )
    monkeypatch.setattr(
        inbox_service.deepseek_client, "classify_emails",
        lambda *a: [{"email_index": 0, "category": "offer", "application_id": app_id,
                     "suggested_status": "Accepted", "summary": "Offer!"}],
    )

    job_id = client.post("/api/inbox/sync").json()["job_id"]
    status = _wait(client, f"/api/inbox/jobs/{job_id}")
    assert status["status"] == "succeeded"
    assert status["result"] == {"scanned": 1, "analyzed": 1, "new_suggestions": 1, "ignored": 0}

    suggestion = client.get("/api/inbox/suggestions").json()[0]
    response = client.post(f"/api/inbox/suggestions/{suggestion['id']}/accept", json={})
    assert response.json() == {"application_id": app_id}
    assert client.get(f"/api/applications/{app_id}").json()["status"] == "Accepted"
    assert client.post(f"/api/inbox/suggestions/{suggestion['id']}/accept", json={}).status_code == 409
    assert client.get("/api/inbox/suggestions?view=history").json()[0]["state"] == "accepted"
    assert client.get("/api/inbox/suggestions?view=bogus").status_code == 422


def test_inbox_unknown_ids(client):
    assert client.post("/api/inbox/suggestions/1/accept", json={}).status_code == 404
    assert client.post("/api/inbox/suggestions/1/dismiss").status_code == 404
    assert client.get("/api/inbox/jobs/x").status_code == 404
    assert client.post("/api/inbox/jobs/x/cancel").status_code == 404
