import json
import logging
import os
import re
import time
from datetime import datetime, timezone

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
    pass


class ResponseTruncatedError(DeepSeekError):
    pass


def _api_key():
    load_dotenv()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key or key == "your-deepseek-api-key-here":
        raise DeepSeekError(
            "DEEPSEEK_API_KEY is not configured. Add your real key to the .env file."
        )
    return key


def _model():
    load_dotenv()
    return os.getenv("DEEPSEEK_MODEL") or DEFAULT_MODEL


def _admissibility_guidance(admissibility_percent):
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


def _chat_completion(messages, json_mode=True, max_tokens=4096):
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


def _chat_completion_with_budget(messages, json_mode, max_tokens, retries):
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


def _chat_completion_latex(messages, retries=2):
    return _chat_completion_with_budget(messages, False, DEFAULT_MAX_TOKENS, retries)


def _strip_code_fence(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def _parse_json_response(raw_text):
    return json.loads(_strip_code_fence(raw_text))


def _chat_completion_json(messages, max_tokens=DEFAULT_MAX_TOKENS, retries=2):
    return _chat_completion_with_budget(messages, True, max_tokens, retries)


def _request_json(messages, max_tokens=DEFAULT_MAX_TOKENS):
    raw = _chat_completion_json(messages, max_tokens=max_tokens)
    try:
        return _parse_json_response(raw)
    except json.JSONDecodeError:
        fix_messages = messages + [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": "Your previous response was not valid JSON. Return ONLY the corrected, "
                "valid JSON object described earlier — nothing else, no markdown fences.",
            },
        ]
        raw_retry = _chat_completion_json(fix_messages, max_tokens=max_tokens)
        return _parse_json_response(raw_retry)


def generate_resume(job_description, base_document, characteristics_document, admissibility_percent):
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
    resume.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
    return resume


def refine_resume(current_resume, instruction, base_document, characteristics_document, admissibility_percent):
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
    resume.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
    assistant_message = envelope.get("assistant_message") or "Resume updated per your instructions."
    return resume, assistant_message


def generate_resume_latex(job_description, base_document, characteristics_document, admissibility_percent):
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


def shorten_resume_latex(current_latex, characteristics_document, admissibility_percent):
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


def fix_resume_latex(current_latex, error_log):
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


def refine_resume_latex(current_latex, instruction, characteristics_document, admissibility_percent):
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


def evaluate_ats_score(resume_text, job_description):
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
    return result.get("ats_score", 0), result.get("keywords", [])


def _extract_pdf_text(pdf_path):
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _finalize_latex(
    latex,
    pdf_output_path,
    job_description,
    characteristics_document,
    admissibility_percent,
    max_fix_attempts,
    max_shorten_attempts,
):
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
    job_description,
    base_document,
    characteristics_document,
    admissibility_percent,
    pdf_output_path,
    max_fix_attempts=2,
    max_shorten_attempts=1,
):
    latex = generate_resume_latex(
        job_description, base_document, characteristics_document, admissibility_percent
    )
    return _finalize_latex(
        latex, pdf_output_path, job_description, characteristics_document,
        admissibility_percent, max_fix_attempts, max_shorten_attempts,
    )


def refine_tailored_resume(
    current_latex,
    instruction,
    job_description,
    characteristics_document,
    admissibility_percent,
    pdf_output_path,
    max_fix_attempts=2,
    max_shorten_attempts=1,
):
    latex, assistant_message = refine_resume_latex(
        current_latex, instruction, characteristics_document, admissibility_percent
    )
    latex, ats_score, keywords = _finalize_latex(
        latex, pdf_output_path, job_description, characteristics_document,
        admissibility_percent, max_fix_attempts, max_shorten_attempts,
    )
    return latex, assistant_message, ats_score, keywords


def _compile_with_fix_retries(latex, pdf_output_path, max_fix_attempts):
    from ai.latex_compiler import compile_latex, LatexCompileError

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


def classify_emails(emails, applications, statuses):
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
    return result.get("results", [])


def analyze_application(job_posting, job_url, cv_text, statuses):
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
