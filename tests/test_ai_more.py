"""Extra coverage for ``ai/``: LaTeX source safety, LLM wrappers, Gmail parsing edge cases."""

import email
from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest

from ai import deepseek_client as ds
from ai import gmail_client, latex_compiler
from ai.latex_compiler import LatexCompileError

# --- LaTeX source is untrusted ---------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        r"\input{/etc/passwd}",
        r"\input /etc/passwd",
        r"\include{../../secrets}",
        r"\input{C:/Windows/win.ini}",
        r"\input{\\server\share\x}",
        r"\input{~/.ssh/id_rsa}",
        r"\openin5=/etc/hosts",
        r"\includegraphics[width=1cm]{/etc/passwd}",
        r"\verbatiminput{../x}",
        r"\immediate\write18{rm -rf /}",
        r"\write18{id}",
        r"\openout3=evil.tex",
        r"\immediate \write 3 {x}",
    ],
)
def test_dangerous_latex_is_refused_before_tectonic_runs(source, monkeypatch):
    monkeypatch.setattr(latex_compiler, "_tectonic_path", MagicMock(side_effect=AssertionError("must not run")))
    with pytest.raises(LatexCompileError, match="not allowed"):
        latex_compiler.compile_latex(source, "out.pdf")


@pytest.mark.parametrize(
    "source",
    [
        r"\documentclass{article}\usepackage[utf8]{inputenc}\begin{document}Hi\end{document}",
        r"\input{glyphtounicode}",
        r"\includegraphics[width=2cm]{photo.png}",
        r"\section{Input and output}",
    ],
)
def test_ordinary_latex_passes_the_safety_check(source):
    latex_compiler.check_source_is_safe(source)


# --- DeepSeek wrappers (HTTP mocked) -----------------------------------------------------------


@pytest.fixture
def latex_replies(monkeypatch):
    queue, prompts = [], []

    def fake(messages, retries=2):
        prompts.append(messages)
        return queue.pop(0)

    monkeypatch.setattr(ds, "_chat_completion_latex", fake)
    return queue, prompts


@pytest.fixture
def json_replies(monkeypatch):
    queue, prompts = [], []

    def fake(messages):
        prompts.append(messages)
        return queue.pop(0)

    monkeypatch.setattr(ds, "_request_json", fake)
    return queue, prompts


def test_refine_resume_returns_resume_and_message(json_replies):
    queue, prompts = json_replies
    queue.append({"resume": {"summary": "new"}, "assistant_message": "Done."})
    resume, message = ds.refine_resume({"summary": "old"}, "shorter", "base", "chars", 30)
    assert resume["summary"] == "new" and resume["generated_at"] and message == "Done."
    assert "### USER_INSTRUCTION\nshorter" in prompts[0][1]["content"]

    queue.append({})
    resume, message = ds.refine_resume({}, "x", "b", "c", 30)
    assert message == "Resume updated per your instructions."


def test_latex_helpers_strip_code_fences(latex_replies):
    queue, prompts = latex_replies
    queue.extend(["```latex\n\\doc1\n```", "```\n\\doc2\n```", "\\doc3"])
    assert ds.generate_resume_latex("job", "base", "chars", 30) == "\\doc1"
    assert ds.shorten_resume_latex("\\long", "chars", 30) == "\\doc2"
    assert ds.fix_resume_latex("\\broken", "! error") == "\\doc3"
    assert "### COMPILER_ERROR_LOG\n! error" in prompts[2][1]["content"]


def test_tailored_pipelines_return_latex_score_and_keywords(monkeypatch):
    monkeypatch.setattr(ds, "generate_resume_latex", lambda *a: "\\gen")
    monkeypatch.setattr(ds, "refine_resume_latex", lambda *a: ("\\ref", "msg"))
    finalized = []
    monkeypatch.setattr(
        ds, "_finalize_latex", lambda latex, *a: finalized.append(latex) or (latex + "!", 91, ["kw"])
    )
    assert ds.generate_tailored_resume("job", "base", "chars", 30, "out.pdf") == ("\\gen!", 91, ["kw"])
    assert ds.refine_tailored_resume("\\cur", "ins", "job", "chars", 30, "out.pdf") == ("\\ref!", "msg", 91, ["kw"])
    assert finalized == ["\\gen", "\\ref"]


def test_analyze_and_classify_send_their_inputs(json_replies):
    queue, prompts = json_replies
    queue.extend([{"company": "Acme"}, {"results": [{"email_index": 0}]}])
    assert ds.analyze_application("posting", "", "", ["Pending"]) == {"company": "Acme"}
    user_prompt = prompts[0][1]["content"]
    assert "(none)" in user_prompt and "(no CV provided)" in user_prompt

    email_item = {"from": "a@b.c", "subject": "Hi", "received_at": None, "body": "text"}
    assert ds.classify_emails([email_item], [{"id": 1}], ["Pending"]) == [{"email_index": 0}]
    assert "EMAIL 0" in prompts[1][1]["content"] and "unknown" in prompts[1][1]["content"]


def test_extract_pdf_text_reads_every_page(monkeypatch):
    import pypdf

    page = MagicMock()
    page.extract_text.return_value = "Hello"
    blank = MagicMock()
    blank.extract_text.return_value = None
    monkeypatch.setattr(pypdf, "PdfReader", lambda path: MagicMock(pages=[page, blank]))
    assert ds._extract_pdf_text("x.pdf") == "Hello\n"


def test_keywords_default_to_empty_list(json_replies):
    queue, _ = json_replies
    queue.append({"ats_score": "88", "keywords": None})
    assert ds.evaluate_ats_score("text", "job") == (88, [])


def test_count_pdf_pages(monkeypatch):
    monkeypatch.setattr(latex_compiler, "PdfReader", lambda path: MagicMock(pages=[1, 2, 3]))
    assert latex_compiler.count_pdf_pages("x.pdf") == 3


def test_tectonic_is_found_on_path_or_in_bin(monkeypatch, tmp_path):
    monkeypatch.setattr(latex_compiler.shutil, "which", lambda name: "/usr/bin/tectonic")
    assert latex_compiler._tectonic_path() == "/usr/bin/tectonic"
    monkeypatch.setattr(latex_compiler.shutil, "which", lambda name: None)
    bundled = tmp_path / "tectonic"
    bundled.write_text("x")
    monkeypatch.setattr(latex_compiler, "BUNDLED_TECTONIC", bundled)
    assert latex_compiler._tectonic_path() == str(bundled)


# --- Gmail parsing edge cases --------------------------------------------------------------------


def test_decode_survives_bad_encodings():
    assert gmail_client._decode(None) == ""
    assert gmail_client._decode("=?unknown-charset?q?hi?=") in ("hi", "=?unknown-charset?q?hi?=")


def test_html_only_mail_and_unknown_charset():
    message = EmailMessage()
    message.set_content("<p>Hello <b>there</b></p><script>x()</script>", subtype="html")
    assert gmail_client._body_text(message) == "Hello there"

    raw = (
        b"From: a@b.c\r\nSubject: s\r\nContent-Type: text/plain; charset=no-such-charset\r\n"
        b"Content-Transfer-Encoding: 8bit\r\n\r\ncaf\xc3\xa9 body"
    )
    assert "body" in gmail_client._body_text(email.message_from_bytes(raw))


def test_attachments_are_not_used_as_body():
    message = EmailMessage()
    message.set_content("real body")
    message.add_attachment(b"attachment text", maintype="text", subtype="plain", filename="notes.txt")
    assert gmail_client._body_text(message) == "real body"


def _imap(monkeypatch, search_result, raw_messages=None):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    connection = MagicMock()
    connection.search.return_value = ("OK", [search_result])
    raw_messages = raw_messages or {}

    def fetch(ids, query):
        parts = ids.split(b",")
        return "OK", [(i + b" (X)", raw_messages[i]) for i in parts] + [b")"]

    connection.fetch.side_effect = fetch
    monkeypatch.setattr(gmail_client.imaplib, "IMAP4_SSL", MagicMock(return_value=connection))
    return connection


def test_empty_mailbox_returns_nothing(monkeypatch):
    connection = _imap(monkeypatch, b"")
    assert gmail_client.fetch_job_emails(["Acme"], set()) == {"scanned": 0, "emails": []}
    connection.logout.assert_called_once()


def test_unreachable_gmail_is_a_gmail_error(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    monkeypatch.setattr(gmail_client.imaplib, "IMAP4_SSL", MagicMock(side_effect=OSError("no network")))
    with pytest.raises(gmail_client.GmailError, match="Could not reach Gmail"):
        gmail_client.fetch_job_emails([], set())


def test_message_without_id_gets_a_stable_synthetic_one(monkeypatch):
    message = EmailMessage()
    message["From"] = "jobs@acme.com"
    message["Subject"] = "Interview invitation"
    message["Date"] = "Mon, 05 Oct 2026 10:00:00 +0000"
    message.set_content("hello")
    _imap(monkeypatch, b"7", {b"7": message.as_bytes()})
    result = gmail_client.fetch_job_emails([], set())
    assert result["emails"][0]["message_id"].startswith("imap-7-")
    assert result["emails"][0]["from"] == "jobs@acme.com"


def test_logout_failure_is_ignored(monkeypatch):
    connection = _imap(monkeypatch, b"")
    connection.logout.side_effect = gmail_client.imaplib.IMAP4.error("bye")
    assert gmail_client.fetch_job_emails([], set())["scanned"] == 0
