"""Unit tests for backend services with DeepSeek, Gmail and LaTeX mocked."""

import threading
import time
from datetime import date, timedelta

import pytest

from ai import cancellation
from backend.app.schemas.application import ApplicationCreate, ApplicationUpdate
from backend.app.services import (
    application_assistant,
    application_service,
    ats_service,
    dashboard_service,
    inbox_service,
    job_runner,
    profile_service,
)
from Database.database import Database
from tests.conftest import UNREACHABLE_PG, make_application


def _user_file(root, user, name):
    """Path of a personal file in the user's storage folder (folder created)."""
    folder = root / "storage" / "users" / str(user)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


# --- application_service -----------------------------------------------------


def test_create_and_get_application(db, user):
    created = application_service.create_application(db, user, ApplicationCreate(company="Acme", job="Intern"))
    assert created["date_sent"] == date.today()
    assert created["status"] == "In Progress"
    assert application_service.get_application(db, user, created["id"])["company"] == "Acme"
    assert application_service.get_application(db, user, 999) is None


def test_create_with_resume_stores_file_with_safe_name(db, isolated_cwd, user):
    created = application_service.create_application(db, user, ApplicationCreate(company="Acme", job="Intern"),
        filename="../../evil.pdf", file_bytes=b"%PDF", file_type="pdf",
    )
    stored = isolated_cwd / created["resume_filepath"]
    assert stored.read_bytes() == b"%PDF"
    assert stored.parent == isolated_cwd / "storage" / "users" / str(user) / "resumes"
    assert stored.name.endswith("_evil.pdf")
    assert created["resume_filename"] == "../../evil.pdf"


def test_update_application(db, user):
    app_id = make_application(db, user)
    current = application_service.get_application(db, user, app_id)
    fields = {name: current[name] for name in ApplicationUpdate.model_fields}
    fields.update(status="Interview", interview=True, interview_date=date(2026, 11, 3))
    updated = application_service.update_application(db, user, app_id, ApplicationUpdate(**fields))
    assert updated["status"] == "Interview"
    assert updated["interview"] in (True, 1)
    assert updated["interview_date"] == date(2026, 11, 3)


def test_delete_removes_unused_resume_file(db, isolated_cwd, user):
    created = application_service.create_application(db, user, ApplicationCreate(company="A", job="B"), filename="cv.pdf", file_bytes=b"x", file_type="pdf"
    )
    path = isolated_cwd / created["resume_filepath"]
    assert application_service.delete_application(db, user, created["id"]) is True
    assert not path.exists()
    assert db.fetch_one("SELECT COUNT(*) AS n FROM resumes")["n"] == 0
    assert application_service.delete_application(db, user, created["id"]) is False


def test_delete_keeps_resume_shared_with_another_application(db, isolated_cwd, user):
    first = application_service.create_application(db, user, ApplicationCreate(company="A", job="B"), filename="cv.pdf", file_bytes=b"x", file_type="pdf"
    )
    second_id = make_application(db, user)
    db.execute("UPDATE applications SET resume_id=%s WHERE id=%s", (first["resume_id"], second_id))

    application_service.delete_application(db, user, first["id"])
    assert (isolated_cwd / first["resume_filepath"]).exists()


def test_list_normalizes_legacy_nulls(db, user):
    db.execute("INSERT INTO applications(user_id, company, job) VALUES(%s,%s,%s)", (user, "A", "B"))
    rows = application_service.list_applications(db, user)
    assert rows[0]["notes"] == ""


# --- dashboard_service -------------------------------------------------------


def test_dashboard_empty(db, user):
    overview = dashboard_service.get_dashboard_overview(db, user)
    assert overview["kpis"] == {
        "total_applications": 0, "avg_ats_score": 0.0, "avg_keyword_match": 0.0,
    }
    assert overview["pipeline"] == []


def test_dashboard_aggregates(db, user):
    rows = [
        ("A", "Interview", "2026-09-01", None, 80, 50),
        ("D", "In Progress", None, None, 40, 20),
        ("B", "Rejected", "2026-09-15", "2026-09-25", 60, 70),
        ("C", "Rejected", "2026-10-01", "2026-10-21", None, 90),
    ]
    for company, status, sent, closed, ats, keyword in rows:
        db.execute(
            "INSERT INTO applications(user_id, company, job, status, date_sent, date_closed, ats_score, "
            "keyword_match) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
            (user, company, "Dev", status, sent, closed, ats, keyword),
        )
    overview = dashboard_service.get_dashboard_overview(db, user)
    assert overview["kpis"]["total_applications"] == 4
    assert overview["kpis"]["avg_ats_score"] == 40.0  # In Progress only
    assert overview["kpis"]["avg_keyword_match"] == 20.0
    assert overview["trends"]["applications_per_month"] == [
        {"month": "Sep 2026", "count": 2}, {"month": "Oct 2026", "count": 1},
    ]
    assert {item["status"]: item["count"] for item in overview["trends"]["status_breakdown"]} == {
        "Interview": 1, "In Progress": 1, "Rejected": 2,
    }
    assert [item["company"] for item in overview["top_opportunities"]["by_keyword_match"]] == ["C", "B", "A", "D"]


# --- application_assistant ---------------------------------------------------


def test_extract_cv_text_plain_and_json():
    assert application_assistant.extract_cv_text("cv.txt", b"\xef\xbb\xbfHello") == "Hello"
    assert '"name": "Jane"' in application_assistant.extract_cv_text("cv.json", b'{"name": "Jane"}')


def test_extract_cv_text_docx(tmp_path):
    from docx import Document

    document = Document()
    document.add_paragraph("Python developer")
    path = tmp_path / "cv.docx"
    document.save(path)
    assert application_assistant.extract_cv_text("cv.docx", path.read_bytes()) == "Python developer"


def test_extract_cv_text_errors():
    with pytest.raises(application_assistant.AssistantInputError, match="No text"):
        application_assistant.extract_cv_text("cv.txt", b"   ")
    with pytest.raises(application_assistant.AssistantInputError, match="Could not read"):
        application_assistant.extract_cv_text("cv.pdf", b"not a pdf")


def test_analyze_requires_posting(user):
    with pytest.raises(application_assistant.AssistantInputError):
        application_assistant.analyze(user, "   ")


def test_analyze_sanitizes_llm_output(monkeypatch, isolated_cwd, user):
    _user_file(isolated_cwd, user, "characteristics_document.md").write_text("Skills: Python", encoding="utf-8")
    seen = {}

    def fake_analyze(posting, url, cv_text, statuses):
        seen.update(posting=posting, cv_text=cv_text, statuses=statuses)
        return {
            "company": "Acme", "job": "Intern", "skills_have": ["Python", " SQL "], "status": "Hired!",
            "ats_score": "87.4", "keyword_match": 140, "interest_level": "abc", "notes": None,
        }

    monkeypatch.setattr(application_assistant.deepseek_client, "analyze_application", fake_analyze)
    result = application_assistant.analyze(user, "  Backend intern at Acme  ", " https://acme.test/job ")

    assert seen["posting"] == "Backend intern at Acme"
    assert seen["cv_text"] == "Skills: Python"
    assert result == {
        "company": "Acme", "job_title": "Intern", "job_description": "Backend intern at Acme",
        "skills_have": "Python, SQL", "skills_missing": "", "status": "In Progress",
        "job_url": "https://acme.test/job", "ats_score": 87, "keyword_match": 100, "interest_level": 5,
        "notes": "", "cv_source": "knowledge_base",
    }


def test_analyze_uses_uploaded_cv(monkeypatch, user):
    monkeypatch.setattr(
        application_assistant.deepseek_client, "analyze_application",
        lambda posting, url, cv_text, statuses: {"company": cv_text},
    )
    result = application_assistant.analyze(user, "posting", cv_filename="cv.txt", cv_bytes=b"My CV")
    assert result["company"] == "My CV" and result["cv_source"] == "uploaded_cv"
    assert result["ats_score"] is None


# --- profile_service ---------------------------------------------------------


def test_profile_falls_back_to_example_without_storing_it(db, example_profile, user):
    assert profile_service.load_profile(db, user)["personal_information"]["full_name"] == ""
    assert profile_service.full_name(db, user) == ""
    assert db.fetch_one("SELECT data FROM profile WHERE user_id=%s", (user,)) is None


def test_profile_imports_real_file_once(db, fake_profile, example_profile, user):
    assert profile_service.full_name(db, user) == "Jane Doe"
    fake_profile.unlink()
    assert profile_service.full_name(db, user) == "Jane Doe"


def test_profile_edits_persist_with_titles_and_order(db, fake_profile, tmp_path, user):
    sections = profile_service.get_sections(db, user)
    fields = sections[0]["fields"]
    fields[0]["label"] = "Nombre completo"
    fields.reverse()
    profile_service.save_sections(db, user, sections)
    db.close()

    reopened = Database(**UNREACHABLE_PG, sqlite_path=str(tmp_path / "test.sqlite3"))
    stored = profile_service.get_sections(reopened, user)[0]["fields"]
    assert [field["id"] for field in stored] == [field["id"] for field in fields]
    assert stored[-1]["label"] == "Nombre completo"
    # Renaming a title does not stop the app from finding the name.
    assert profile_service.full_name(reopened, user) == "Jane Doe"
    reopened.close()


def test_profile_languages_keep_their_shape(db, isolated_cwd, user):
    _user_file(isolated_cwd, user, "profile.json").write_text(
        '{"languages": [{"language": "Spanish", "level": "Native"}]}', encoding="utf-8"
    )
    assert profile_service.load_profile(db, user) == {"languages": [{"language": "Spanish", "level": "Native"}]}


def test_profile_missing_everything_is_a_clear_error(db, user):
    with pytest.raises(profile_service.ProfileError, match=r"profile\.example\.json"):
        profile_service.get_sections(db, user)
    assert profile_service.full_name(db, user) == ""


def test_profile_invalid_json(db, isolated_cwd, user):
    _user_file(isolated_cwd, user, "profile.json").write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(profile_service.ProfileError, match="JSON object"):
        profile_service.get_sections(db, user)


# --- application expiry ------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "age_days", "expected"),
    [
        ("In Progress", 46, "Rejected"),
        ("Pending", 90, "Rejected"),
        ("In Progress", 45, "In Progress"),
        ("Interview", 90, "Interview"),
        ("Accepted", 90, "Accepted"),
    ],
)
def test_stale_applications_expire(db, status, age_days, expected, user):
    today = date(2026, 11, 26)
    db.execute(
        "INSERT INTO applications(user_id, company, status, date_sent) VALUES(%s,%s,%s,%s)",
        (user, "Acme", status, today - timedelta(days=age_days)),
    )
    application_service.expire_stale_applications(db, user, today=today)
    row = db.fetch_one("SELECT status, date_closed FROM applications")
    assert row["status"] == expected and row["date_closed"] is None


# --- ats_service (DeepSeek + LaTeX mocked) -----------------------------------


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace both DeepSeek pipelines; the LaTeX one writes a fake PDF."""
    calls = {}

    def generate_resume(job, base, chars, admissibility):
        calls["json"] = (job, admissibility)
        return {"summary": "S", "company": "Acme"}

    def generate_tailored_resume(job, base, chars, admissibility, pdf_path):
        calls["latex"] = pdf_path
        return "\\documentclass{article}", 88, ["python"]

    def refine_resume(resume, instruction, base, chars, admissibility):
        return {**resume, "summary": instruction}, "json ok"

    def refine_tailored_resume(latex, instruction, job, chars, admissibility, pdf_path):
        return latex + "%edited", "Made it shorter.", 91, ["sql"]

    for name, fn in [
        ("generate_resume", generate_resume),
        ("generate_tailored_resume", generate_tailored_resume),
        ("refine_resume", refine_resume),
        ("refine_tailored_resume", refine_tailored_resume),
    ]:
        monkeypatch.setattr(ats_service.deepseek_client, name, fn)
    return calls


def test_generate_draft_saves_draft_and_pdf_path(db, fake_llm, fake_profile, isolated_cwd, user):
    draft_id = ats_service.generate_draft(db, user, "Backend job", 30)
    draft = ats_service.get_draft(db, user, draft_id)

    assert draft["ats_score"] == 88
    assert draft["resume_json"]["keywords"] == ["python"]
    assert draft["resume_latex"] == "\\documentclass{article}"
    assert draft["resume_json"]["personal_information"]["full_name"] == "Jane Doe"
    assert draft["resume_json"]["personal_information"]["location"] == "Springfield, Nowhere"
    assert "docx_path" not in draft
    assert draft["pdf_path"].replace("\\", "/").startswith(f"storage/users/{user}/resumes/draft_")
    assert fake_llm["json"] == ("Backend job", 30)


def test_generate_draft_without_profile_keeps_llm_contact_info(db, fake_llm, user):
    draft_id = ats_service.generate_draft(db, user, "job", 0)
    assert "personal_information" not in ats_service.get_draft(db, user, draft_id)["resume_json"]


def test_generate_draft_replaces_previous_only_after_success(db, fake_llm, user):
    first = ats_service.generate_draft(db, user, "job", 30)
    second = ats_service.generate_draft(db, user, "job", 30, discard_draft_id=first)
    assert ats_service.get_draft(db, user, first) is None
    assert ats_service.get_draft(db, user, second) is not None


def test_generate_draft_failure_keeps_previous(db, fake_llm, monkeypatch, user):
    first = ats_service.generate_draft(db, user, "job", 30)

    def boom(*args):
        raise ats_service.deepseek_client.DeepSeekError("down")

    monkeypatch.setattr(ats_service.deepseek_client, "generate_tailored_resume", boom)
    with pytest.raises(ats_service.deepseek_client.DeepSeekError):
        ats_service.generate_draft(db, user, "job", 30, discard_draft_id=first)
    assert ats_service.get_draft(db, user, first) is not None


def test_refine_draft_updates_and_records_chat(db, fake_llm, user):
    draft_id = ats_service.generate_draft(db, user, "job", 30)
    ats_service.add_user_message(db, user, draft_id, "shorter")
    ats_service.refine_draft(db, user, draft_id, "shorter")

    draft = ats_service.get_draft(db, user, draft_id)
    assert draft["resume_latex"].endswith("%edited")
    assert draft["ats_score"] == 91
    assert draft["resume_json"]["summary"] == "shorter"
    assert [(m["role"], m["content"]) for m in draft["messages"]] == [
        ("user", "shorter"), ("assistant", "Made it shorter."),
    ]


def test_refine_draft_cancelled_closes_chat_turn(db, fake_llm, user):
    draft_id = ats_service.generate_draft(db, user, "job", 30)
    event = threading.Event()
    event.set()
    cancellation.bind(event)
    try:
        with pytest.raises(cancellation.Cancelled):
            ats_service.refine_draft(db, user, draft_id, "x")
    finally:
        cancellation.bind(None)
    messages = ats_service.get_draft(db, user, draft_id)["messages"]
    assert messages[-1]["content"].startswith("Stopped")


def test_refine_missing_draft(db, user):
    with pytest.raises(ValueError, match="Draft not found"):
        ats_service.refine_draft(db, user, 404, "x")


def test_documents_roundtrip(isolated_cwd, user):
    saved = ats_service.save_documents(user, "\\doc", "# chars")
    assert saved == {"base_document": "\\doc", "characteristics_document": "# chars"}


# --- inbox_service (Gmail + DeepSeek mocked) ---------------------------------


def _email(message_id, subject="Interview"):
    return {"message_id": message_id, "from": "hr@acme.com", "subject": subject, "received_at": None, "body": "Body"}


def test_sync_inbox_stores_pending_and_ignored(db, monkeypatch, user):
    app_id = make_application(db, user)
    emails = [_email("<a>"), _email("<b>", "Newsletter")]
    seen = {}

    def fake_fetch(company_names, skip_message_ids):
        seen.update(companies=company_names, skip=skip_message_ids)
        return {"scanned": 10, "emails": emails}

    monkeypatch.setattr(inbox_service.gmail_client, "fetch_job_emails", fake_fetch)
    monkeypatch.setattr(
        inbox_service.deepseek_client, "classify_emails",
        lambda batch, apps, statuses: [
            {"email_index": 0, "category": "interview", "application_id": app_id,
             "suggested_status": "Interview", "interview_date": "2026-11-05T10:00", "summary": "Call"},
            {"email_index": 1, "is_job_related": False},
            {"email_index": 7},  # out of range: ignored
        ],
    )

    result = inbox_service.sync_inbox(db, user)
    assert result == {"scanned": 10, "analyzed": 2, "new_suggestions": 1, "ignored": 1}
    assert seen["companies"] == ["Acme"] and seen["skip"] == set()

    pending = inbox_service.list_suggestions(db, user, "pending")
    assert len(pending) == 1
    assert pending[0]["interview_date"] == date(2026, 11, 5)
    assert pending[0]["app_company"] == "Acme"


def test_clean_result_drops_hallucinated_ids_and_statuses():
    index, fields = inbox_service._clean_result(
        {"email_index": "0", "category": "weird", "application_id": 99, "suggested_status": "Promoted"},
        [_email("<a>")], {1, 2},
    )
    assert index == 0
    assert fields["category"] == "other_update"
    assert fields["application_id"] is None
    assert fields["suggested_status"] is None
    assert inbox_service._clean_result({"email_index": None}, [], set()) is None


def _insert_suggestion(db, user, application_id=None, **overrides):
    values = {
        "message_id": "<m>", "subject": "Interview", "category": "interview", "company": "Globex",
        "job": "Dev", "suggested_status": "Interview", "interview_date": "2026-11-05",
        "summary": "Pick a slot", "received_at": "2026-10-20 09:00:00", **overrides,
    }
    db.execute(
        "INSERT INTO email_suggestions(user_id, message_id, subject, category, application_id, company, job, "
        "suggested_status, interview_date, summary, received_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (user, values["message_id"], values["subject"], values["category"], application_id, values["company"],
         values["job"], values["suggested_status"], values["interview_date"], values["summary"],
         values["received_at"]),
    )
    return db.fetch_one("SELECT id FROM email_suggestions WHERE message_id=%s", (values["message_id"],))["id"]


def test_accept_suggestion_updates_matched_application(db, user):
    app_id = make_application(db, user, notes="Applied online")
    suggestion_id = _insert_suggestion(db, user, application_id=app_id)

    assert inbox_service.accept_suggestion(db, user, suggestion_id) == app_id
    application = application_service.get_application(db, user, app_id)
    assert application["status"] == "Interview"
    assert application["interview_date"] == date(2026, 11, 5)
    assert application["notes"] == "Applied online\n[Email 2026-10-20] Interview — Pick a slot"
    assert inbox_service.list_suggestions(db, user, "history")[0]["state"] == "accepted"

    with pytest.raises(ValueError, match="already handled"):
        inbox_service.accept_suggestion(db, user, suggestion_id)


def test_accept_rejection_sets_date_closed(db, user):
    app_id = make_application(db, user)
    suggestion_id = _insert_suggestion(db, user, application_id=app_id, suggested_status="Rejected", interview_date=None)
    inbox_service.accept_suggestion(db, user, suggestion_id)
    assert application_service.get_application(db, user, app_id)["date_closed"] == date.today()


def test_accept_without_match_creates_application(db, user):
    suggestion_id = _insert_suggestion(db, user)
    new_id = inbox_service.accept_suggestion(db, user, suggestion_id, status="Pending")
    created = application_service.get_application(db, user, new_id)
    assert (created["company"], created["job"], created["status"]) == ("Globex", "Dev", "Pending")
    assert created["interview_date"] == date(2026, 11, 5)


def test_accept_missing_target_and_suggestion(db, user):
    with pytest.raises(LookupError):
        inbox_service.accept_suggestion(db, user, 404)
    suggestion_id = _insert_suggestion(db, user)
    with pytest.raises(LookupError, match="no longer exists"):
        inbox_service.accept_suggestion(db, user, suggestion_id, application_id=999)


def test_dismiss_suggestion(db, user):
    suggestion_id = _insert_suggestion(db, user)
    inbox_service.dismiss_suggestion(db, user, suggestion_id)
    assert inbox_service.list_suggestions(db, user, "pending") == []
    with pytest.raises(LookupError):
        inbox_service.dismiss_suggestion(db, user, 404)


# --- job_runner --------------------------------------------------------------

OWNER = 1


def _wait_for(job_id, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = job_runner.get_job(job_id, OWNER)
        if job["status"] != "running":
            return job
        time.sleep(0.01)
    return job_runner.get_job(job_id, OWNER)


def test_job_succeeds():
    job = _wait_for(job_runner.start_job(lambda a, b=0: a + b, 2, b=3, owner=OWNER))
    assert (job["status"], job["result"], job["error"]) == ("succeeded", 5, None)


def test_job_failure_is_captured():
    def boom():
        raise RuntimeError("nope")

    job = _wait_for(job_runner.start_job(boom, owner=OWNER))
    assert (job["status"], job["error"]) == ("failed", "nope")


def test_job_cancel_sets_event_and_keeps_cancelled_status():
    started = threading.Event()

    def work():
        started.set()
        while True:
            cancellation.check()
            time.sleep(0.01)

    job_id = job_runner.start_job(work, owner=OWNER)
    assert started.wait(1)
    assert job_runner.cancel_job(job_id, OWNER) is True
    assert _wait_for(job_id)["status"] == "cancelled"
    assert job_runner.cancel_job("unknown", OWNER) is False


def test_job_time_limit_marks_failed():
    def work():
        while True:
            cancellation.check()
            time.sleep(0.01)

    job_id = job_runner.start_job(work, owner=OWNER, time_limit=0.05)
    job = _wait_for(job_id)
    assert job["status"] == "failed" and "time limit" in job["error"]
