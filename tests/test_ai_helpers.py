"""Tests for the smaller ai modules: prompts, knowledge base, LaTeX compiler, DOCX renderer, Gmail parsing."""

import subprocess
from datetime import datetime
from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest
from docx import Document

from ai import gmail_client, knowledge_base, latex_compiler, prompts, resume_renderer

# --- prompts -----------------------------------------------------------------


def test_render_system_prompt_fills_placeholders_and_appends_contract():
    text = prompts.render_system_prompt("analyze_application", statuses="A, B")
    assert "one of A, B" in text
    assert text.endswith(prompts.PROMPT_DEFINITIONS["analyze_application"]["output_format"])


def test_render_leaves_latex_braces_alone(isolated_cwd):
    prompts.save_prompts({"fix_latex": "Fix \\begin{document} {admissibility}"})
    text = prompts.render_system_prompt("fix_latex")
    assert "\\begin{document}" in text and "{admissibility}" in text


def test_save_and_reset_prompt_override(isolated_cwd):
    listed = prompts.save_prompts({"evaluate_ats": "Custom"})
    entry = next(item for item in listed if item["key"] == "evaluate_ats")
    assert entry["is_custom"] and entry["content"] == "Custom"

    listed = prompts.save_prompts({"evaluate_ats": None})
    entry = next(item for item in listed if item["key"] == "evaluate_ats")
    assert not entry["is_custom"] and entry["content"] == entry["default"]


def test_saving_the_default_text_is_not_an_override(isolated_cwd):
    default = prompts.PROMPT_DEFINITIONS["fix_latex"]["default"]
    prompts.save_prompts({"fix_latex": default})
    assert prompts._load_overrides() == {}


def test_unknown_prompt_key_raises_and_saves_nothing(isolated_cwd):
    with pytest.raises(KeyError):
        prompts.save_prompts({"evaluate_ats": "x", "nope": "y"})
    assert prompts._load_overrides() == {}


def test_corrupt_prompts_file_is_ignored(isolated_cwd):
    (isolated_cwd / "storage" / "prompts.json").write_text("{broken", encoding="utf-8")
    assert prompts._load_overrides() == {}


# --- knowledge base ----------------------------------------------------------


def test_knowledge_base_roundtrip(isolated_cwd):
    assert knowledge_base.load_base_document() == ""
    knowledge_base.save_base_document("\\documentclass{article}")
    knowledge_base.save_characteristics_document("# Skills")
    assert knowledge_base.load_base_document() == "\\documentclass{article}"
    assert knowledge_base.load_characteristics_document() == "# Skills"


# --- LaTeX compiler (Tectonic mocked) ----------------------------------------


def test_missing_tectonic_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(latex_compiler.shutil, "which", lambda name: None)
    monkeypatch.setattr(latex_compiler, "BUNDLED_TECTONIC", tmp_path / "none")
    monkeypatch.setattr(latex_compiler, "WINDOWS_BUNDLED_TECTONIC", tmp_path / "none.exe")
    with pytest.raises(latex_compiler.LatexCompileError, match="Tectonic"):
        latex_compiler.compile_latex("x", str(tmp_path / "out.pdf"))


def test_compile_latex_copies_produced_pdf(monkeypatch, tmp_path):
    monkeypatch.setattr(latex_compiler, "_tectonic_path", lambda: "tectonic")

    def fake_run(cmd, cwd, **kwargs):
        (tmp_path / "seen.tex").write_text(latex_compiler.Path(cmd[1]).read_text(encoding="utf-8"), encoding="utf-8")
        (latex_compiler.Path(cwd) / "resume.pdf").write_bytes(b"%PDF-fake")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(latex_compiler.subprocess, "run", fake_run)
    output = tmp_path / "nested" / "out.pdf"
    assert latex_compiler.compile_latex("\\documentclass{article}", str(output)) == str(output)
    assert output.read_bytes() == b"%PDF-fake"
    assert (tmp_path / "seen.tex").read_text(encoding="utf-8") == "\\documentclass{article}"


def test_compile_latex_failure_returns_log_tail(monkeypatch, tmp_path):
    monkeypatch.setattr(latex_compiler, "_tectonic_path", lambda: "tectonic")
    log = "\n".join(f"line {i}" for i in range(100))
    monkeypatch.setattr(
        latex_compiler.subprocess, "run", MagicMock(return_value=subprocess.CompletedProcess([], 1, "", log))
    )
    with pytest.raises(latex_compiler.LatexCompileError) as info:
        latex_compiler.compile_latex("x", str(tmp_path / "out.pdf"))
    assert str(info.value).splitlines() == [f"line {i}" for i in range(60, 100)]


def test_compile_latex_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(latex_compiler, "_tectonic_path", lambda: "tectonic")
    monkeypatch.setattr(
        latex_compiler.subprocess, "run", MagicMock(side_effect=subprocess.TimeoutExpired("tectonic", 90))
    )
    with pytest.raises(latex_compiler.LatexCompileError, match="timed out"):
        latex_compiler.compile_latex("x", str(tmp_path / "out.pdf"))


# --- DOCX renderer -----------------------------------------------------------


def test_render_docx_sections_and_bold_headings(isolated_cwd):
    resume = {
        "personal_information": {"full_name": "Jane Doe", "email": "jane@example.com"},
        "summary": "Backend developer.",
        "skills": ["Python", "SQL"],
        "experience": [{"company": "Acme", "role": "Intern", "dates": "2025", "bullets": ["Built APIs"]}],
        "projects": [{"name": "CV Manager", "description": "Job tracker", "bullets": []}],
        "education": [{"institution": "Uni", "degree": "BSc CS", "dates": "2026"}],
        "languages": ["English"],
    }
    path = resume_renderer.render_docx(resume, str(isolated_cwd / "out.docx"))
    document = Document(path)
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts[0] == "Jane Doe"
    assert "Python, SQL" in texts and "Built APIs" in texts
    heading = next(p for p in document.paragraphs if p.text == "Intern — Acme (2025)")
    # Regression: Paragraph.bold was set (a no-op); the run must be bold.
    assert all(run.bold for run in heading.runs)


def test_render_docx_handles_empty_resume(isolated_cwd):
    path = resume_renderer.render_docx({}, str(isolated_cwd / "empty.docx"))
    assert Document(path).paragraphs[0].text == "Resume"


def test_output_paths_are_under_generated_dir(isolated_cwd):
    pdf, docx = resume_renderer.output_paths(7, "20260101000000")
    assert pdf.endswith("7_20260101000000.pdf") and docx.endswith("7_20260101000000.docx")
    assert (isolated_cwd / resume_renderer.OUTPUT_DIR).is_dir()


# --- Gmail parsing (no network) ----------------------------------------------


def test_gmail_status_without_credentials():
    assert gmail_client.status() == {"configured": False, "address": "", "lookback_days": 14}


def test_gmail_app_password_spaces_are_removed(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", " me@example.com ")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
    assert gmail_client._credentials() == ("me@example.com", "abcdefghijklmnop")


@pytest.mark.parametrize(("value", "expected"), [("30", 30), ("0", 1), ("abc", 14)])
def test_lookback_days(monkeypatch, value, expected):
    monkeypatch.setenv("GMAIL_LOOKBACK_DAYS", value)
    assert gmail_client.lookback_days() == expected


def test_fetch_requires_configuration():
    with pytest.raises(gmail_client.GmailError, match="not configured"):
        gmail_client.fetch_job_emails([], set())


def test_job_related_prefilter():
    assert gmail_client._looks_job_related("jobs@acme.com", "Your application", [])
    assert gmail_client._looks_job_related("news@shop.com", "Hello from Acme", ["acme"])
    assert not gmail_client._looks_job_related("news@shop.com", "50% off shoes", ["acme"])


def test_body_text_prefers_plain_and_falls_back_to_html():
    message = EmailMessage()
    message.set_content("Plain body")
    message.add_alternative("<p>HTML <b>body</b></p>", subtype="html")
    assert gmail_client._body_text(message) == "Plain body"

    html_only = EmailMessage()
    html_only.set_content("<p>Hello<br>there</p><script>x()</script>", subtype="html")
    assert gmail_client._body_text(html_only) == "Hello\nthere"


def test_decode_encoded_header():
    assert gmail_client._decode("=?utf-8?q?Entrevista_t=C3=A9cnica?=") == "Entrevista técnica"
    assert gmail_client._decode(None) == ""


def test_received_at_parsing():
    assert gmail_client._received_at("not a date") is None
    parsed = gmail_client._received_at("Mon, 05 Oct 2026 10:00:00 +0000")
    assert isinstance(parsed, datetime) and parsed.tzinfo is None
    assert gmail_client.format_received_at(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02 03:04:05"


def test_fetch_job_emails_with_fake_imap(monkeypatch):
    """Exercise the IMAP flow end to end against a fake server object."""
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")

    job = EmailMessage()
    job["Message-ID"] = "<job-1>"
    job["From"] = "Acme Talent <talent@acme.com>"
    job["Subject"] = "Interview invitation"
    job["Date"] = "Mon, 05 Oct 2026 10:00:00 +0000"
    job.set_content("Please pick a slot.")
    spam = EmailMessage()
    spam["Message-ID"] = "<spam>"
    spam["From"] = "shop@example.com"
    spam["Subject"] = "Big sale"
    spam.set_content("Buy now")
    seen = EmailMessage()
    seen["Message-ID"] = "<seen>"
    seen["From"] = "jobs@acme.com"
    seen["Subject"] = "Application received"
    seen.set_content("Thanks")

    raw = {b"1": job.as_bytes(), b"2": spam.as_bytes(), b"3": seen.as_bytes()}
    connection = MagicMock()
    connection.search.return_value = ("OK", [b"1 2 3"])

    def fetch(ids, query):
        if b"," in ids or query.startswith("(BODY.PEEK[HEADER"):
            return "OK", [(imap_id + b" (BODY[HEADER])", raw[imap_id]) for imap_id in ids.split(b",")]
        return "OK", [(ids + b" (BODY[])", raw[ids])]

    connection.fetch.side_effect = fetch
    monkeypatch.setattr(gmail_client.imaplib, "IMAP4_SSL", MagicMock(return_value=connection))

    result = gmail_client.fetch_job_emails(["Acme"], skip_message_ids={"<seen>"})

    assert result["scanned"] == 3
    assert [item["message_id"] for item in result["emails"]] == ["<job-1>"]
    assert result["emails"][0]["from"] == "Acme Talent <talent@acme.com>"
    assert result["emails"][0]["body"] == "Please pick a slot."
    connection.select.assert_called_once_with("INBOX", readonly=True)
    connection.logout.assert_called_once()


def test_fetch_job_emails_bad_login(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "wrong")
    connection = MagicMock()
    connection.login.side_effect = gmail_client.imaplib.IMAP4.error("AUTHENTICATIONFAILED")
    monkeypatch.setattr(gmail_client.imaplib, "IMAP4_SSL", MagicMock(return_value=connection))
    with pytest.raises(gmail_client.GmailError, match="App Password"):
        gmail_client.fetch_job_emails([], set())
    connection.logout.assert_called_once()


def test_knowledge_base_falls_back_to_example_template(isolated_cwd):
    """A missing personal file falls back to the shipped ``*.example.*`` template."""
    storage = isolated_cwd / "storage"
    storage.mkdir(exist_ok=True)
    (storage / "base_document.example.tex").write_text("EXAMPLE TEX", encoding="utf-8")
    (storage / "characteristics_document.example.md").write_text("# Example", encoding="utf-8")

    assert knowledge_base.load_base_document() == "EXAMPLE TEX"
    assert knowledge_base.load_characteristics_document() == "# Example"

    # Once the real file exists it always wins over the example.
    knowledge_base.save_base_document("REAL TEX")
    assert knowledge_base.load_base_document() == "REAL TEX"
