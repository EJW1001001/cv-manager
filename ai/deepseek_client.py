"""DeepSeek chat-completions client and the LLM workflows built on it.

Every LLM feature of the app goes through this module:

* resume generation as LaTeX (compiled to PDF, auto-fixed and shortened to one page) and
  as structured JSON (stored with the draft),
* chat refinement of both representations,
* ATS scoring of the final PDF text,
* the Add Application assistant and the Gmail inbox classifier.

System prompts come from :mod:`ai.prompts` (user-editable in the UI). All HTTP errors are
raised as :class:`DeepSeekError` with a user-readable message, and every request checks
:mod:`ai.cancellation` before and after the network call so "Stop" works mid-job.
Tests mock :func:`_chat_completion` (or ``requests.post``); no test hits the real API.
"""

import json
import logging
import os
import re
import time
from datetime import UTC, datetime
from typing import Any

import requests
from dotenv import load_dotenv

from ai import cancellation
from ai.prompts import render_system_prompt

API_URL = "https://api.deepseek.com/chat/completions"
# deepseek-v4-pro can take many minutes per call (or hang) under load; flash answers in seconds.
# Override with DEEPSEEK_MODEL in .env (e.g. DEEPSEEK_MODEL=deepseek-v4-pro).
DEFAULT_MODEL = "deepseek-flash"
REQUEST_TIMEOUT = 300
# deepseek-v4-pro reasons before answering and that reasoning counts toward max_tokens,
# so budgets must leave plenty of room. Only the tokens actually used are billed.
DEFAULT_MAX_TOKENS = 32768
MAX_TOKENS_CEILING = 131072

# uvicorn's logger is shown in the server console at INFO level.
logger = logging.getLogger("uvicorn.error")

class DeepSeekError(Exception):
    """Any failure talking to DeepSeek, with a message safe to show to the user."""


class ResponseTruncatedError(DeepSeekError):
    """The reply hit ``max_tokens`` (``finish_reason == "length"``); retry with more budget."""


def _api_key() -> str:
    """Return ``DEEPSEEK_API_KEY`` from the environment / ``.env``.

    Raises:
        DeepSeekError: The key is missing or still the ``.env.example`` placeholder.
    """
    load_dotenv()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key or key == "your-deepseek-api-key-here":
        raise DeepSeekError(
            "DEEPSEEK_API_KEY is not configured. Add your real key to the .env file."
        )
    return key


def _model() -> str:
    """Model name: ``DEEPSEEK_MODEL`` if set, else :data:`DEFAULT_MODEL`."""
    load_dotenv()
    return os.getenv("DEEPSEEK_MODEL") or DEFAULT_MODEL


def _admissibility_guidance(admissibility_percent: int) -> str:
    """Translate the 0-100 "admissibility" slider into an instruction for the prompt.

    Admissibility is how far the model may go beyond facts in the knowledge base
    (0 = only literal facts, high = may add plausible adjacent technologies).
    """
    if admissibility_percent <= 0:
        return "0%: use ONLY items literally present in the Knowledge Base. Never invent skills or tools."
    if admissibility_percent <= 30:
        return (
            f"{admissibility_percent}%: you may add a small number of tools/technologies not in the "
            "Knowledge Base only if they have a low learning curve and are closely adjacent to the "
            "candidate's real skills (e.g. they know NumPy/Pandas, so Matplotlib is reasonable)."
        )
    if admissibility_percent <= 70:
        return (
            f"{admissibility_percent}%: you may add moderately related technologies commonly paired "
            "with the candidate's real skills, even if not explicitly listed."
        )
    return (
        f"{admissibility_percent}%: you may stretch aggressively to maximize the ATS score, adding "
        "plausible related technologies, as long as the resume never becomes obviously false."
    )


def _chat_completion(messages: list[dict], json_mode: bool = True, max_tokens: int = 4096) -> str:
    """Send one chat-completions request and return the assistant message text.

    Args:
        messages: OpenAI-style ``[{"role": ..., "content": ...}]`` list.
        json_mode: Ask the API for a JSON object response.
        max_tokens: Completion budget (reasoning tokens count toward it).

    Raises:
        ResponseTruncatedError: The reply was cut off by ``max_tokens``.
        DeepSeekError: Network error, auth/balance problem or malformed response.
        ai.cancellation.Cancelled: The job was stopped before or during the request.
    """
    payload = {
        "model": _model(),
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    cancellation.check()
    started = time.monotonic()
    try:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {_api_key()}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as error:
        raise DeepSeekError(f"Could not reach DeepSeek API: {error}") from error

    # The user may have pressed Stop while this request was in flight: drop its result.
    cancellation.check()
    if response.status_code == 402:
        raise DeepSeekError(
            "Your DeepSeek account has no balance left. Top it up at https://platform.deepseek.com/top_up "
            "and try again."
        )
    if response.status_code == 401:
        raise DeepSeekError("DeepSeek rejected the API key. Check DEEPSEEK_API_KEY in the .env file.")
    if response.status_code != 200:
        raise DeepSeekError(f"DeepSeek API error ({response.status_code}): {response.text}")

    try:
        choice = response.json()["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, ValueError) as error:
        # DeepSeek sometimes answers 200 with an error body (e.g. during an outage); show it.
        raise DeepSeekError(
            f"DeepSeek returned no answer ({error}). It may be having an outage — check "
            f"https://status.deepseek.com. Response: {response.text[:300]}"
        ) from error

    usage = response.json().get("usage", {})
    logger.info(
        "DeepSeek call (%s): %.1fs, prompt=%s tokens, completion=%s tokens, finish=%s",
        payload["model"],
        time.monotonic() - started,
        usage.get("prompt_tokens"),
        usage.get("completion_tokens"),
        choice.get("finish_reason"),
    )

    if choice.get("finish_reason") == "length":
        raise ResponseTruncatedError(
            "DeepSeek's response was cut off (max_tokens exceeded) before finishing."
        )

    return content


def _chat_completion_with_budget(messages: list[dict], json_mode: bool, max_tokens: int, retries: int) -> str:
    """Call :func:`_chat_completion`, doubling ``max_tokens`` after each truncated reply."""
    # Retrying with the same budget fails the same way, so each retry doubles it.
    budget = max_tokens
    for attempt in range(retries + 1):
        try:
            return _chat_completion(messages, json_mode=json_mode, max_tokens=budget)
        except ResponseTruncatedError:
            if attempt == retries or budget >= MAX_TOKENS_CEILING:
                break
            budget = min(budget * 2, MAX_TOKENS_CEILING)
    kind = "JSON response" if json_mode else "response"
    raise DeepSeekError(
        f"DeepSeek's {kind} kept getting cut off before finishing, even with a {budget}-token budget. "
        "Try a shorter instruction or a shorter Characteristics document."
    )


def _chat_completion_latex(messages: list[dict], retries: int = 2) -> str:
    """Plain-text completion with the large default budget (LaTeX documents are long)."""
    return _chat_completion_with_budget(messages, False, DEFAULT_MAX_TOKENS, retries)


def _strip_code_fence(text: str) -> str:
    """Remove a leading ```lang / trailing ``` fence that models add despite instructions."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def _parse_json_response(raw_text: str) -> Any:
    """Parse JSON, tolerating a surrounding Markdown code fence."""
    return json.loads(_strip_code_fence(raw_text))


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Like :func:`_parse_json_response` but require a JSON object (callers use ``.get``).

    Raises:
        ValueError: Invalid JSON (``json.JSONDecodeError`` is a subclass) or not an object.
    """
    data = _parse_json_response(raw_text)
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    return data


def _chat_completion_json(messages: list[dict], max_tokens: int = DEFAULT_MAX_TOKENS, retries: int = 2) -> str:
    """JSON-mode completion with truncation retries."""
    return _chat_completion_with_budget(messages, True, max_tokens, retries)


def _request_json(messages: list[dict], max_tokens: int = DEFAULT_MAX_TOKENS) -> dict[str, Any]:
    """Call the API in JSON mode and parse the reply, asking once for a fix if it is invalid.

    Raises:
        DeepSeekError: The reply is still not a JSON object after the fix-up request.
    """
    raw = _chat_completion_json(messages, max_tokens=max_tokens)
    try:
        return _parse_json_object(raw)
    except ValueError:
        fix_messages = [
            *messages,
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": "Your previous response was not valid JSON. Return ONLY the corrected, "
                "valid JSON object described earlier — nothing else, no markdown fences.",
            },
        ]
        raw_retry = _chat_completion_json(fix_messages, max_tokens=max_tokens)
        try:
            return _parse_json_object(raw_retry)
        except ValueError as error:
            # Surface as DeepSeekError so API routes answer 502 instead of a bare 500.
            raise DeepSeekError(f"DeepSeek did not return valid JSON: {error}") from error


def generate_resume(
    job_description: str, base_document: str, characteristics_document: str, admissibility_percent: int
) -> dict[str, Any]:
    """Generate the structured-JSON resume (schema in ``ai.prompts.RESUME_SCHEMA_HINT``)."""
    system_prompt = render_system_prompt("generate_resume", admissibility=_admissibility_guidance(admissibility_percent))
    user_prompt = (
        f"### JOB_DESCRIPTION\n{job_description}\n\n"
        f"### BASE_DOCUMENT\n{base_document}\n\n"
        f"### CHARACTERISTICS_DOCUMENT\n{characteristics_document}\n\n"
        f"### ADMISSIBILITY_PERCENT\n{admissibility_percent}\n\n"
        "Return ONLY the JSON object described in the system instructions."
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    resume = _request_json(messages)
    resume.setdefault("generated_at", datetime.now(UTC).isoformat())
    return resume


def refine_resume(
    current_resume: dict[str, Any],
    instruction: str,
    base_document: str,
    characteristics_document: str,
    admissibility_percent: int,
) -> tuple[dict[str, Any], str]:
    """Apply a chat instruction to the JSON resume.

    Returns:
        ``(updated_resume, assistant_message)``.
    """
    system_prompt = render_system_prompt("refine_resume", admissibility=_admissibility_guidance(admissibility_percent))
    user_prompt = (
        f"### CURRENT_RESUME_JSON\n{json.dumps(current_resume, indent=2)}\n\n"
        f"### USER_INSTRUCTION\n{instruction}\n\n"
        f"### BASE_DOCUMENT\n{base_document}\n\n"
        f"### CHARACTERISTICS_DOCUMENT\n{characteristics_document}\n\n"
        f"### ADMISSIBILITY_PERCENT\n{admissibility_percent}\n\n"
        "Return ONLY the two-key JSON object described in the system instructions."
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    envelope = _request_json(messages)
    resume = envelope.get("resume", {})
    resume.setdefault("generated_at", datetime.now(UTC).isoformat())
    assistant_message = envelope.get("assistant_message") or "Resume updated per your instructions."
    return resume, assistant_message


def generate_resume_latex(
    job_description: str, base_document: str, characteristics_document: str, admissibility_percent: int
) -> str:
    """Generate the tailored LaTeX source from the candidate's LaTeX template (not compiled)."""
    system_prompt = render_system_prompt("generate_latex", admissibility=_admissibility_guidance(admissibility_percent))
    user_prompt = (
        f"### JOB_DESCRIPTION\n{job_description}\n\n"
        f"### BASE_DOCUMENT\n{base_document}\n\n"
        f"### CHARACTERISTICS_DOCUMENT\n{characteristics_document}\n\n"
        f"### ADMISSIBILITY_PERCENT\n{admissibility_percent}\n\n"
        "Return ONLY the complete LaTeX source as described."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    raw = _chat_completion_latex(messages)
    return _strip_code_fence(raw)


def shorten_resume_latex(current_latex: str, characteristics_document: str, admissibility_percent: int) -> str:
    """Ask the model to trim a LaTeX resume that compiled to more than one page."""
    system_prompt = render_system_prompt("shorten_latex", admissibility=_admissibility_guidance(admissibility_percent))
    user_prompt = (
        f"### CURRENT_LATEX\n{current_latex}\n\n"
        f"### CHARACTERISTICS_DOCUMENT\n{characteristics_document}\n\n"
        "Return ONLY the shortened, complete LaTeX source."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    raw = _chat_completion_latex(messages)
    return _strip_code_fence(raw)


def fix_resume_latex(current_latex: str, error_log: str) -> str:
    """Ask the model to fix LaTeX that failed to compile, given the compiler log tail."""
    system_prompt = render_system_prompt("fix_latex")
    user_prompt = (
        f"### LATEX_SOURCE\n{current_latex}\n\n"
        f"### COMPILER_ERROR_LOG\n{error_log}\n\n"
        "Return ONLY the corrected, complete LaTeX source."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    raw = _chat_completion_latex(messages)
    return _strip_code_fence(raw)


def refine_resume_latex(
    current_latex: str, instruction: str, characteristics_document: str, admissibility_percent: int
) -> tuple[str, str]:
    """Apply a chat instruction to the LaTeX resume.

    The model answers ``MESSAGE: ...`` + ``---LATEX---`` + source; if it ignores that
    format the whole reply is treated as LaTeX and a generic message is used.

    Returns:
        ``(latex_source, assistant_message)``.
    """
    system_prompt = render_system_prompt("refine_latex", admissibility=_admissibility_guidance(admissibility_percent))
    user_prompt = (
        f"### CURRENT_LATEX\n{current_latex}\n\n"
        f"### USER_INSTRUCTION\n{instruction}\n\n"
        f"### CHARACTERISTICS_DOCUMENT\n{characteristics_document}\n\n"
        "Return the MESSAGE/---LATEX---/source format described in the system instructions."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    raw = _chat_completion_latex(messages)
    raw = _strip_code_fence(raw)

    if "---LATEX---" in raw:
        message_part, latex_part = raw.split("---LATEX---", 1)
    else:
        message_part, latex_part = "", raw

    assistant_message = message_part.strip()
    if assistant_message.upper().startswith("MESSAGE:"):
        assistant_message = assistant_message[len("MESSAGE:"):].strip()
    if not assistant_message:
        assistant_message = "Resume updated per your instructions."

    return latex_part.strip(), assistant_message


def evaluate_ats_score(resume_text: str, job_description: str) -> tuple[int, list[str]]:
    """Score resume text against a job description.

    Returns:
        ``(ats_score, keywords)`` with the score clamped to 0-100.
    """
    system_prompt = render_system_prompt("evaluate_ats")
    user_prompt = (
        f"### RESUME_TEXT\n{resume_text}\n\n"
        f"### JOB_DESCRIPTION\n{job_description}\n\n"
        "Return ONLY the JSON object described."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    result = _request_json(messages)
    return _score(result.get("ats_score")), list(result.get("keywords") or [])


def _score(value: Any) -> int:
    """Coerce an LLM-provided score (int, float or numeric string) to an int in 0-100.

    ``DraftOut.ats_score`` is an ``int``; a reply such as ``85.5`` used to make the draft
    endpoint fail validation.
    """
    try:
        return max(0, min(100, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return 0


def _extract_pdf_text(pdf_path: str) -> str:
    """Extract text the way an ATS would see it, so the score reflects the real PDF."""
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _finalize_latex(
    latex: str,
    pdf_output_path: str,
    job_description: str,
    characteristics_document: str,
    admissibility_percent: int,
    max_fix_attempts: int,
    max_shorten_attempts: int,
) -> tuple[str, int, list[str]]:
    """Compile (auto-fixing errors), shorten to one page if needed, then ATS-score the PDF.

    Returns:
        ``(final_latex, ats_score, keywords)``; the PDF is written to ``pdf_output_path``.
    """
    from ai.latex_compiler import count_pdf_pages

    latex = _compile_with_fix_retries(latex, pdf_output_path, max_fix_attempts)

    for _ in range(max_shorten_attempts):
        if count_pdf_pages(pdf_output_path) <= 1:
            break
        latex = shorten_resume_latex(latex, characteristics_document, admissibility_percent)
        latex = _compile_with_fix_retries(latex, pdf_output_path, max_fix_attempts)

    resume_text = _extract_pdf_text(pdf_output_path)
    ats_score, keywords = evaluate_ats_score(resume_text, job_description)
    return latex, ats_score, keywords


def generate_tailored_resume(
    job_description: str,
    base_document: str,
    characteristics_document: str,
    admissibility_percent: int,
    pdf_output_path: str,
    max_fix_attempts: int = 2,
    max_shorten_attempts: int = 1,
) -> tuple[str, int, list[str]]:
    """Full LaTeX pipeline for a new resume: generate, compile, fit to one page, score.

    Returns:
        ``(latex, ats_score, keywords)``.

    Raises:
        DeepSeekError: An API call failed or the LaTeX never compiled.
    """
    latex = generate_resume_latex(
        job_description, base_document, characteristics_document, admissibility_percent
    )
    return _finalize_latex(
        latex, pdf_output_path, job_description, characteristics_document,
        admissibility_percent, max_fix_attempts, max_shorten_attempts,
    )


def refine_tailored_resume(
    current_latex: str,
    instruction: str,
    job_description: str,
    characteristics_document: str,
    admissibility_percent: int,
    pdf_output_path: str,
    max_fix_attempts: int = 2,
    max_shorten_attempts: int = 1,
) -> tuple[str, str, int, list[str]]:
    """Full LaTeX pipeline for a chat edit.

    Returns:
        ``(latex, assistant_message, ats_score, keywords)``.
    """
    latex, assistant_message = refine_resume_latex(
        current_latex, instruction, characteristics_document, admissibility_percent
    )
    latex, ats_score, keywords = _finalize_latex(
        latex, pdf_output_path, job_description, characteristics_document,
        admissibility_percent, max_fix_attempts, max_shorten_attempts,
    )
    return latex, assistant_message, ats_score, keywords


def _compile_with_fix_retries(latex: str, pdf_output_path: str, max_fix_attempts: int) -> str:
    """Compile ``latex``; on failure send the error log back to the model, up to N times.

    Returns:
        The LaTeX source that finally compiled.

    Raises:
        DeepSeekError: Still failing after ``max_fix_attempts`` fixes (this includes
            Tectonic not being installed).
    """
    from ai.latex_compiler import LatexCompileError, compile_latex

    last_error = None
    for attempt in range(max_fix_attempts + 1):
        try:
            compile_latex(latex, pdf_output_path)
            return latex
        except LatexCompileError as error:
            last_error = error
            if attempt < max_fix_attempts:
                latex = fix_resume_latex(latex, str(error))

    raise DeepSeekError(f"The generated LaTeX could not be compiled: {last_error}")


def classify_emails(emails: list[dict], applications: list[dict], statuses: list[str]) -> list[dict]:
    """Classify a batch of emails against the tracked applications.

    Returns:
        Raw per-email results (``email_index``, ``category``, ``application_id``...).
        They are validated by ``inbox_service._clean_result``, not here.
    """
    system_prompt = render_system_prompt("classify_emails", statuses=", ".join(statuses))
    email_blocks = "\n\n".join(
        f"--- EMAIL {index} ---\nFrom: {item['from']}\nSubject: {item['subject']}\n"
        f"Date: {item['received_at'] or 'unknown'}\n\n{item['body']}"
        for index, item in enumerate(emails)
    )
    user_prompt = (
        f"### APPLICATIONS\n{json.dumps(applications, ensure_ascii=False)}\n\n"
        f"### EMAILS\n{email_blocks}\n\n"
        "Return ONLY the JSON object described, with one result per email."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    result = _request_json(messages)
    results = result.get("results", [])
    return results if isinstance(results, list) else []


def analyze_application(job_posting: str, job_url: str, cv_text: str, statuses: list[str]) -> dict[str, Any]:
    """Extract Add Application form fields from a posting and the candidate's CV text."""
    system_prompt = render_system_prompt("analyze_application", statuses=", ".join(statuses))
    user_prompt = (
        f"### JOB_POSTING\n{job_posting}\n\n"
        f"### JOB_URL\n{job_url or '(none)'}\n\n"
        f"### CANDIDATE_CV\n{cv_text or '(no CV provided)'}\n\n"
        "Return ONLY the JSON object described."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    return _request_json(messages)
