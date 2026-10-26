"""Tests for ai.deepseek_client with the HTTP layer mocked (no real API calls)."""

import json
from unittest.mock import MagicMock

import pytest
import requests

from ai import deepseek_client as ds
from ai.latex_compiler import LatexCompileError


def _response(status=200, content="{}", finish_reason="stop"):
    response = MagicMock()
    response.status_code = status
    body = {
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
    response.json.return_value = body
    response.text = json.dumps(body)
    return response


@pytest.fixture
def api_key(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")


@pytest.fixture
def replies(monkeypatch):
    """Queue of canned _chat_completion replies; records the messages sent."""
    queue, calls = [], []

    def fake(messages, json_mode=True, max_tokens=4096):
        calls.append({"messages": messages, "json_mode": json_mode, "max_tokens": max_tokens})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(ds, "_chat_completion", fake)
    return queue, calls


def test_missing_api_key_is_a_clear_error():
    with pytest.raises(ds.DeepSeekError, match="DEEPSEEK_API_KEY"):
        ds._api_key()


def test_placeholder_api_key_is_rejected(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "your-deepseek-api-key-here")
    with pytest.raises(ds.DeepSeekError):
        ds._api_key()


def test_chat_completion_success_sends_json_mode(api_key, monkeypatch):
    post = MagicMock(return_value=_response(content='{"ok": true}'))
    monkeypatch.setattr(ds.requests, "post", post)

    assert ds._chat_completion([{"role": "user", "content": "hi"}]) == '{"ok": true}'
    payload = post.call_args.kwargs["json"]
    assert payload["response_format"] == {"type": "json_object"}
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"


@pytest.mark.parametrize(
    ("status", "message"), [(401, "rejected the API key"), (402, "no balance"), (500, "API error \\(500\\)")]
)
def test_chat_completion_maps_http_errors(api_key, monkeypatch, status, message):
    monkeypatch.setattr(ds.requests, "post", MagicMock(return_value=_response(status=status)))
    with pytest.raises(ds.DeepSeekError, match=message):
        ds._chat_completion([])


def test_chat_completion_network_error(api_key, monkeypatch):
    monkeypatch.setattr(ds.requests, "post", MagicMock(side_effect=requests.ConnectionError("down")))
    with pytest.raises(ds.DeepSeekError, match="Could not reach"):
        ds._chat_completion([])


def test_chat_completion_malformed_body(api_key, monkeypatch):
    response = _response()
    response.json.return_value = {"error": "outage"}
    monkeypatch.setattr(ds.requests, "post", MagicMock(return_value=response))
    with pytest.raises(ds.DeepSeekError, match="no answer"):
        ds._chat_completion([])


def test_truncated_reply_raises(api_key, monkeypatch):
    monkeypatch.setattr(ds.requests, "post", MagicMock(return_value=_response(finish_reason="length")))
    with pytest.raises(ds.ResponseTruncatedError):
        ds._chat_completion([])


def test_budget_doubles_after_truncation(replies):
    queue, calls = replies
    queue.extend([ds.ResponseTruncatedError("cut"), "done"])
    assert ds._chat_completion_with_budget([], False, 1000, retries=2) == "done"
    assert [call["max_tokens"] for call in calls] == [1000, 2000]


def test_budget_gives_up_after_retries(replies):
    queue, _ = replies
    queue.extend([ds.ResponseTruncatedError("cut")] * 3)
    with pytest.raises(ds.DeepSeekError, match="kept getting cut off"):
        ds._chat_completion_with_budget([], True, 1000, retries=2)


def test_strip_code_fence():
    assert ds._strip_code_fence('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert ds._strip_code_fence("  plain  ") == "plain"


def test_request_json_asks_for_a_fix_once(replies):
    queue, calls = replies
    queue.extend(["not json", '{"a": 1}'])
    assert ds._request_json([{"role": "user", "content": "x"}]) == {"a": 1}
    assert calls[1]["messages"][-2] == {"role": "assistant", "content": "not json"}


def test_request_json_raises_deepseek_error_when_still_invalid(replies):
    """Regression: used to escape as JSONDecodeError (HTTP 500) instead of DeepSeekError (502)."""
    queue, _ = replies
    queue.extend(["nope", "still nope"])
    with pytest.raises(ds.DeepSeekError, match="valid JSON"):
        ds._request_json([])


def test_request_json_rejects_non_object(replies):
    queue, _ = replies
    queue.extend(["[1, 2]", "[3]"])
    with pytest.raises(ds.DeepSeekError):
        ds._request_json([])


@pytest.mark.parametrize(("raw", "expected"), [(85.6, 86), ("90", 90), (150, 100), (-3, 0), (None, 0), ("abc", 0)])
def test_evaluate_ats_score_coerces_score(replies, raw, expected):
    queue, _ = replies
    queue.append(json.dumps({"ats_score": raw, "keywords": ["python"]}))
    assert ds.evaluate_ats_score("resume", "job") == (expected, ["python"])


def test_admissibility_guidance_bands():
    assert "ONLY" in ds._admissibility_guidance(0)
    assert ds._admissibility_guidance(20).startswith("20%")
    assert "moderately" in ds._admissibility_guidance(50)
    assert "aggressively" in ds._admissibility_guidance(90)


def test_refine_resume_latex_parses_message_and_source(replies):
    queue, _ = replies
    queue.append("MESSAGE: Shortened the summary.\n---LATEX---\n\\documentclass{article}")
    latex, message = ds.refine_resume_latex("old", "shorter", "chars", 30)
    assert latex == "\\documentclass{article}"
    assert message == "Shortened the summary."


def test_refine_resume_latex_without_separator(replies):
    queue, _ = replies
    queue.append("\\documentclass{article}")
    latex, message = ds.refine_resume_latex("old", "x", "chars", 30)
    assert latex == "\\documentclass{article}"
    assert message == "Resume updated per your instructions."


def test_generate_resume_sets_generated_at(replies):
    queue, calls = replies
    queue.append('{"summary": "hi"}')
    resume = ds.generate_resume("job", "base", "chars", 30)
    assert resume["summary"] == "hi" and resume["generated_at"]
    assert "### JOB_DESCRIPTION\njob" in calls[0]["messages"][1]["content"]


def test_compile_with_fix_retries_asks_llm_to_fix(monkeypatch):
    attempts = []

    def fake_compile(source, path):
        attempts.append(source)
        if source == "broken":
            raise LatexCompileError("! Undefined control sequence")
        return path

    monkeypatch.setattr("ai.latex_compiler.compile_latex", fake_compile)
    monkeypatch.setattr(ds, "fix_resume_latex", lambda latex, log: "fixed")
    assert ds._compile_with_fix_retries("broken", "out.pdf", max_fix_attempts=2) == "fixed"
    assert attempts == ["broken", "fixed"]


def test_compile_with_fix_retries_gives_up(monkeypatch):
    monkeypatch.setattr(
        "ai.latex_compiler.compile_latex", MagicMock(side_effect=LatexCompileError("Tectonic not found"))
    )
    monkeypatch.setattr(ds, "fix_resume_latex", lambda latex, log: latex)
    with pytest.raises(ds.DeepSeekError, match="could not be compiled"):
        ds._compile_with_fix_retries("x", "out.pdf", max_fix_attempts=1)


def test_finalize_latex_shortens_multi_page_pdf(monkeypatch):
    pages = iter([2, 1])
    monkeypatch.setattr("ai.latex_compiler.compile_latex", lambda source, path: path)
    monkeypatch.setattr("ai.latex_compiler.count_pdf_pages", lambda path: next(pages))
    monkeypatch.setattr(ds, "shorten_resume_latex", lambda latex, chars, adm: "short")
    monkeypatch.setattr(ds, "_extract_pdf_text", lambda path: "pdf text")
    monkeypatch.setattr(ds, "evaluate_ats_score", lambda text, job: (77, ["sql"]))

    result = ds._finalize_latex("long", "out.pdf", "job", "chars", 30, 2, max_shorten_attempts=2)
    assert result == ("short", 77, ["sql"])


def test_cancellation_is_checked_before_request(api_key, monkeypatch):
    import threading

    from ai import cancellation

    event = threading.Event()
    event.set()
    cancellation.bind(event)
    post = MagicMock()
    monkeypatch.setattr(ds.requests, "post", post)
    try:
        with pytest.raises(cancellation.Cancelled):
            ds._chat_completion([])
    finally:
        cancellation.bind(None)
    post.assert_not_called()
