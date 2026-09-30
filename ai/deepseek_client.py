import json
import os
import re
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-pro"
REQUEST_TIMEOUT = 120
LATEX_MAX_TOKENS = 16384

RESUME_SCHEMA_HINT = """{
  "personal_information": {"full_name": "", "email": "", "phone": "", "location": "", "linkedin_url": "", "github_url": ""},
  "summary": "",
  "skills": ["..."],
  "experience": [
    {"company": "", "role": "", "dates": "", "bullets": ["..."]}
  ],
  "projects": [
    {"name": "", "description": "", "bullets": ["..."]}
  ],
  "education": [
    {"institution": "", "degree": "", "dates": ""}
  ],
  "certifications": ["..."],
  "languages": ["..."],
  "keywords": ["..."],
  "ats_score": 0,
  "generated_at": "",
  "job_title": "",
  "company": ""
}"""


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
        "model": MODEL,
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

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

    if response.status_code != 200:
        raise DeepSeekError(f"DeepSeek API error ({response.status_code}): {response.text}")

    try:
        choice = response.json()["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, ValueError) as error:
        raise DeepSeekError(f"Unexpected DeepSeek response shape: {error}") from error

    if choice.get("finish_reason") == "length":
        raise ResponseTruncatedError(
            "DeepSeek's response was cut off (max_tokens exceeded) before finishing."
        )

    return content


def _chat_completion_latex(messages, retries=2):
    last_error = None
    for _ in range(retries + 1):
        try:
            return _chat_completion(messages, json_mode=False, max_tokens=LATEX_MAX_TOKENS)
        except ResponseTruncatedError as error:
            last_error = error
    raise DeepSeekError(
        "DeepSeek's response kept getting cut off before finishing, even after retries. "
        "Try shortening the Characteristics document, or generate again."
    ) from last_error


def _strip_code_fence(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def _parse_json_response(raw_text):
    return json.loads(_strip_code_fence(raw_text))


def _chat_completion_json(messages, max_tokens=8192, retries=1):
    last_error = None
    for _ in range(retries + 1):
        try:
            return _chat_completion(messages, json_mode=True, max_tokens=max_tokens)
        except ResponseTruncatedError as error:
            last_error = error
    raise DeepSeekError(
        "DeepSeek's JSON response kept getting cut off before finishing, even after retries."
    ) from last_error


def _request_json(messages, max_tokens=8192):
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
    system_prompt = (
        "You are an expert ATS resume writer. Respond with ONLY one valid JSON object, "
        "no markdown fences, no prose before or after it.\n"
        f"The JSON MUST match exactly this schema:\n{RESUME_SCHEMA_HINT}\n"
        "You will be given two documents written by the candidate:\n"
        "- BASE_DOCUMENT: written in LaTeX source. It contains personal information, professional "
        "summary, education, and languages. Read through the LaTeX markup and extract the actual "
        "facts/content — ignore LaTeX commands and formatting, they are not part of the data.\n"
        "- CHARACTERISTICS_DOCUMENT: written in Markdown. It contains skills, certifications, work "
        "experience, projects, technologies, soft skills, and possibly formatting/style preferences.\n"
        "Read both documents carefully — they are the ONLY source of truth about the candidate. "
        "Identity, contact, and education facts must come verbatim from them — never invented.\n"
        f"Admissibility rule: {_admissibility_guidance(admissibility_percent)}\n"
        "Any invented (not literally present in the documents) item must still appear in \"keywords\".\n"
        "If the CHARACTERISTICS_DOCUMENT specifies formatting preferences (bullet counts, tone, "
        "section order, etc.), follow them.\n"
        "Set \"ats_score\" to your own honest 0-100 estimate of how well this resume matches the "
        "job description using standard ATS keyword-matching heuristics."
    )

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
    system_prompt = (
        "You are an expert ATS resume writer helping the user edit an existing resume via chat "
        "instructions. Respond with ONLY one valid JSON object, no markdown fences, no prose.\n"
        "The JSON MUST have exactly two top-level keys: \"resume\" (the FULL updated resume JSON, "
        f"matching this schema, preserving unaffected fields:\n{RESUME_SCHEMA_HINT}\n) and "
        "\"assistant_message\" (a short, friendly, one-to-two sentence note describing what you "
        "changed).\n"
        f"Admissibility rule: {_admissibility_guidance(admissibility_percent)}\n"
        "The candidate's BASE_DOCUMENT (LaTeX source — read through the markup for the actual facts) "
        "and CHARACTERISTICS_DOCUMENT (Markdown) remain the only source of truth about them — keep "
        "obeying any formatting preferences written there."
    )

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


LATEX_SYSTEM_PROMPT = (
    "You are an expert LaTeX resume writer. You will be given a LaTeX resume template "
    "written by the candidate (BASE_DOCUMENT). It has a FIXED part (the preamble — "
    "everything from \\documentclass through \\begin{{document}} — and the header block "
    "with name, location, phone, email, LinkedIn and GitHub links) and a VARIABLE part "
    "(Profile, Core Skills, Selected Technical Projects, Technical Experience, and "
    "Additional Information/Languages sections).\n"
    "Your task: output a COMPLETE, compilable LaTeX document that:\n"
    "1. Copies the preamble EXACTLY, character for character, with no changes whatsoever.\n"
    "2. Copies the header block (name, location, phone, email, LinkedIn, GitHub) EXACTLY as "
    "given, character for character — never omit, shorten, or alter the links.\n"
    "3. Rewrites ONLY the Profile, Core Skills, Selected Technical Projects, Technical "
    "Experience, and Additional Information/Languages sections, tailored to the job "
    "description, using facts from CHARACTERISTICS_DOCUMENT (the candidate's full catalog "
    "of skills/certifications/experience/projects, in Markdown).\n"
    "4. Matches the SAME density/length as the example content in BASE_DOCUMENT for those "
    "sections (same approximate number of skill lines, the same number of projects with "
    "similar bullet counts, one experience entry with a similar number of bullets) so the "
    "final document fits on EXACTLY ONE PAGE, like the example.\n"
    "5. {admissibility}\n"
    "6. Output ONLY the raw LaTeX source. No markdown fences, no explanations, no prose "
    "before or after — the output is compiled directly with a LaTeX engine."
)


def generate_resume_latex(job_description, base_document, characteristics_document, admissibility_percent):
    system_prompt = LATEX_SYSTEM_PROMPT.format(
        admissibility=f"Admissibility rule: {_admissibility_guidance(admissibility_percent)}"
    )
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
    system_prompt = (
        "You are an expert LaTeX resume writer. The candidate's compiled resume currently "
        "overflows past one page. Shorten the VARIABLE sections (Profile, Core Skills, "
        "Selected Technical Projects, Technical Experience, Additional Information) so the "
        "document fits on EXACTLY ONE PAGE — tighten wording, trim the least relevant "
        "bullets, but keep the strongest, most quantified achievements. "
        "Copy the preamble and header block EXACTLY, character for character, unchanged. "
        f"Admissibility rule: {_admissibility_guidance(admissibility_percent)}\n"
        "Output ONLY the complete corrected LaTeX source — no markdown fences, no prose."
    )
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
    system_prompt = (
        "You are an expert LaTeX debugger. The following LaTeX document failed to compile. "
        "Fix ONLY the syntax error(s) causing the failure — do not change the wording, "
        "content, structure, or formatting otherwise. "
        "Output ONLY the complete corrected LaTeX source — no markdown fences, no prose."
    )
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
    system_prompt = (
        "You are an expert LaTeX resume writer helping the user edit an existing resume via "
        "chat instructions. Copy the preamble and header block EXACTLY, character for "
        "character, unchanged, unless the instruction explicitly asks to change contact "
        "info. Apply the user's instruction to the VARIABLE sections while keeping the "
        "document fitting on EXACTLY ONE PAGE.\n"
        f"Admissibility rule: {_admissibility_guidance(admissibility_percent)}\n"
        "Output format — first line starts with 'MESSAGE: ' followed by a short, friendly "
        "one-sentence summary of what you changed. Then, on its own line, write exactly "
        "'---LATEX---'. Then output the COMPLETE updated LaTeX source. Nothing else, no "
        "markdown fences."
    )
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
    system_prompt = (
        "You are an ATS (Applicant Tracking System) evaluator. You will be given the plain "
        "text extracted from a candidate's resume PDF — exactly as an ATS parser would read "
        "it — and a job description. Respond with ONLY one valid JSON object: "
        '{"ats_score": 0, "keywords": ["..."]}\n'
        "ats_score: your honest 0-100 estimate of how well this resume matches the job "
        "description, using standard ATS keyword-matching heuristics.\n"
        "keywords: the job-relevant keywords actually found in the resume text."
    )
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
