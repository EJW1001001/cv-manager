"""System prompts for every LLM feature, with per-user overrides stored in ``storage/users/<id>/prompts.json``.

Each prompt has two parts:

* ``default`` - the editable instructions, shown in the Resume Generator's Prompts tab.
  Saving a custom version writes it to the user's ``prompts.json``; resetting removes it.
* ``output_format`` - the fixed contract the backend parses (JSON schema, the
  ``---LATEX---`` separator...). It is always appended and cannot be edited, so a
  custom prompt can never break parsing.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

# Custom prompts are per user: the path of the current user's overrides file is bound for the
# duration of a request/job with :func:`use_prompts_path`. With nothing bound, defaults apply.
_prompts_path: ContextVar[str | None] = ContextVar("prompts_path", default=None)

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

# Each prompt has an editable part ("default") and a fixed output contract
# ("output_format") that the backend parses, so it is always appended as-is.
# Placeholders like {admissibility} are filled in at request time.
PROMPT_DEFINITIONS = {
    "generate_latex": {
        "label": "Generate resume (LaTeX)",
        "description": "Main prompt: writes the tailored one-page LaTeX resume that becomes the PDF.",
        "placeholders": ["admissibility"],
        "default": (
            "You are an expert LaTeX resume writer. You will be given a LaTeX resume template "
            "written by the candidate (BASE_DOCUMENT). It has a FIXED part (the preamble — "
            "everything from \\documentclass through \\begin{document} — and the header block "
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
            "5. Admissibility rule: {admissibility}"
        ),
        "output_format": (
            "Output ONLY the raw LaTeX source. No markdown fences, no explanations, no prose "
            "before or after — the output is compiled directly with a LaTeX engine."
        ),
    },
    "generate_resume": {
        "label": "Generate resume (structured data)",
        "description": "Extracts a structured JSON version of the tailored resume, stored with the draft.",
        "placeholders": ["admissibility"],
        "default": (
            "You are an expert ATS resume writer.\n"
            "You will be given two documents written by the candidate:\n"
            "- BASE_DOCUMENT: written in LaTeX source. It contains personal information, professional "
            "summary, education, and languages. Read through the LaTeX markup and extract the actual "
            "facts/content — ignore LaTeX commands and formatting, they are not part of the data.\n"
            "- CHARACTERISTICS_DOCUMENT: written in Markdown. It contains skills, certifications, work "
            "experience, projects, technologies, soft skills, and possibly formatting/style preferences.\n"
            "Read both documents carefully — they are the ONLY source of truth about the candidate. "
            "Identity, contact, and education facts must come verbatim from them — never invented.\n"
            "Admissibility rule: {admissibility}\n"
            "Any invented (not literally present in the documents) item must still appear in \"keywords\".\n"
            "If the CHARACTERISTICS_DOCUMENT specifies formatting preferences (bullet counts, tone, "
            "section order, etc.), follow them.\n"
            "Set \"ats_score\" to your own honest 0-100 estimate of how well this resume matches the "
            "job description using standard ATS keyword-matching heuristics."
        ),
        "output_format": (
            "Respond with ONLY one valid JSON object, no markdown fences, no prose before or after it.\n"
            "The JSON MUST match exactly this schema:\n" + RESUME_SCHEMA_HINT
        ),
    },
    "shorten_latex": {
        "label": "Shorten to one page",
        "description": "Runs when the compiled PDF overflows past one page.",
        "placeholders": ["admissibility"],
        "default": (
            "You are an expert LaTeX resume writer. The candidate's compiled resume currently "
            "overflows past one page. Shorten the VARIABLE sections (Profile, Core Skills, "
            "Selected Technical Projects, Technical Experience, Additional Information) so the "
            "document fits on EXACTLY ONE PAGE — tighten wording, trim the least relevant "
            "bullets, but keep the strongest, most quantified achievements. "
            "Copy the preamble and header block EXACTLY, character for character, unchanged.\n"
            "Admissibility rule: {admissibility}"
        ),
        "output_format": "Output ONLY the complete corrected LaTeX source — no markdown fences, no prose.",
    },
    "fix_latex": {
        "label": "Fix LaTeX compile errors",
        "description": "Runs when the generated LaTeX fails to compile, with the compiler error log.",
        "placeholders": [],
        "default": (
            "You are an expert LaTeX debugger. The following LaTeX document failed to compile. "
            "Fix ONLY the syntax error(s) causing the failure — do not change the wording, "
            "content, structure, or formatting otherwise."
        ),
        "output_format": "Output ONLY the complete corrected LaTeX source — no markdown fences, no prose.",
    },
    "refine_latex": {
        "label": "Chat edits (LaTeX)",
        "description": "Applies your chat instructions to the current LaTeX resume.",
        "placeholders": ["admissibility"],
        "default": (
            "You are an expert LaTeX resume writer helping the user edit an existing resume via "
            "chat instructions. Copy the preamble and header block EXACTLY, character for "
            "character, unchanged, unless the instruction explicitly asks to change contact "
            "info. Apply the user's instruction to the VARIABLE sections while keeping the "
            "document fitting on EXACTLY ONE PAGE.\n"
            "Admissibility rule: {admissibility}"
        ),
        "output_format": (
            "Output format — first line starts with 'MESSAGE: ' followed by a short, friendly "
            "one-sentence summary of what you changed. Then, on its own line, write exactly "
            "'---LATEX---'. Then output the COMPLETE updated LaTeX source. Nothing else, no "
            "markdown fences."
        ),
    },
    "refine_resume": {
        "label": "Chat edits (structured data)",
        "description": "Applies your chat instructions to the structured stored JSON resume.",
        "placeholders": ["admissibility"],
        "default": (
            "You are an expert ATS resume writer helping the user edit an existing resume via chat "
            "instructions.\n"
            "Admissibility rule: {admissibility}\n"
            "The candidate's BASE_DOCUMENT (LaTeX source — read through the markup for the actual facts) "
            "and CHARACTERISTICS_DOCUMENT (Markdown) remain the only source of truth about them — keep "
            "obeying any formatting preferences written there."
        ),
        "output_format": (
            "Respond with ONLY one valid JSON object, no markdown fences, no prose.\n"
            "The JSON MUST have exactly two top-level keys: \"resume\" (the FULL updated resume JSON, "
            "matching this schema, preserving unaffected fields:\n" + RESUME_SCHEMA_HINT + "\n) and "
            "\"assistant_message\" (a short, friendly, one-to-two sentence note describing what you "
            "changed)."
        ),
    },
    "evaluate_ats": {
        "label": "ATS score evaluation",
        "description": "Scores the final PDF text against the job description.",
        "placeholders": [],
        "default": (
            "You are an ATS (Applicant Tracking System) evaluator. You will be given the plain "
            "text extracted from a candidate's resume PDF — exactly as an ATS parser would read "
            "it — and a job description.\n"
            "ats_score: your honest 0-100 estimate of how well this resume matches the job "
            "description, using standard ATS keyword-matching heuristics.\n"
            "keywords: the job-relevant keywords actually found in the resume text."
        ),
        "output_format": 'Respond with ONLY one valid JSON object: {"ats_score": 0, "keywords": ["..."]}',
    },
    "analyze_application": {
        "label": "Add Application assistant",
        "description": "Fills the Add Application form from a job description and the candidate's CV.",
        "placeholders": ["statuses"],
        "default": (
            "You are a job-application assistant. You will be given a JOB_POSTING (pasted text, possibly "
            "messy, possibly in Spanish or English), an optional JOB_URL, and the candidate's CV "
            "(CANDIDATE_CV, plain text extracted from their resume).\n"
            "Fill in the candidate's application tracker entry:\n"
            "- company: the hiring company's name (not the job board). Empty string if it cannot be found.\n"
            "- job_title: the exact position title from the posting.\n"
            "- job_description: a clean, well-structured version of the posting — keep responsibilities, "
            "requirements, nice-to-haves, location/modality and salary if present; drop boilerplate, "
            "cookie banners and unrelated page text. Keep the original language.\n"
            "- skills_have: comma-separated skills/technologies required or preferred by the posting that "
            "the CV clearly shows.\n"
            "- skills_missing: comma-separated skills/technologies the posting asks for that are NOT in the CV.\n"
            "- status: one of {statuses}; use \"In Progress\" unless the posting clearly says otherwise.\n"
            "- job_url: the JOB_URL if given, otherwise a URL found in the posting, otherwise empty.\n"
            "- ats_score: your honest 0-100 estimate of how well the CV matches the posting using standard "
            "ATS keyword-matching heuristics.\n"
            "- keyword_match: 0-100 percentage of the posting's key requirements found in the CV.\n"
            "- interest_level: 1-10 estimate of how good a fit/opportunity this is for the candidate "
            "(seniority match, stack overlap, growth).\n"
            "- notes: 2-4 short bullet lines (each starting with \"- \") with the most useful takeaways: "
            "biggest gaps to address, what to highlight in the CV/cover letter, deadlines or modality."
        ),
        "output_format": (
            "Respond with ONLY one valid JSON object, no markdown fences, no prose:\n"
            '{"company": "", "job_title": "", "job_description": "", "skills_have": "", "skills_missing": "", '
            '"status": "In Progress", "job_url": "", "ats_score": 0, "keyword_match": 0, "interest_level": 5, '
            '"notes": ""}'
        ),
    },
    "classify_emails": {
        "label": "Gmail inbox agent",
        "description": "Reads recent job-looking emails and suggests updates to your applications.",
        "placeholders": ["statuses"],
        "default": (
            "You are a job-search assistant that reviews the candidate's recent emails and keeps their "
            "job application tracker up to date.\n"
            "You will be given APPLICATIONS (the candidate's tracked applications, with id, company, job "
            "title and current status) and EMAILS (each with an index, sender, subject, date and body).\n"
            "For EACH email decide:\n"
            "- is_job_related: false for newsletters, marketing, generic job alerts/digests, social "
            "notifications and anything that is not about one of the candidate's own applications or a "
            "direct recruiter contact.\n"
            "- category: one of application_received, interview, assessment, rejection, offer, "
            "recruiter_outreach, other_update, not_job_related.\n"
            "- application_id: the id of the matching application (match on company name, sender domain, "
            "job title), or null if none matches. Never guess an id that is not in APPLICATIONS.\n"
            "- company / job: the company and job title as written in the email (empty string if unknown).\n"
            "- suggested_status: the status the application should move to, one of {statuses}, or null if "
            "no change is needed. Interview invitations -> Interview, rejections -> Rejected, offers -> "
            "Accepted, assessments/coding challenges -> Interview, confirmations of receipt -> null when "
            "the application already exists (otherwise In Progress).\n"
            "- interview_date: YYYY-MM-DD if the email states a concrete interview/assessment date, else null.\n"
            "- summary: one short sentence, in the same language as the email, saying what happened and "
            "any action the candidate must take (deadlines, links to schedule, documents to send)."
        ),
        "output_format": (
            "Respond with ONLY one valid JSON object, no markdown fences, no prose:\n"
            '{"results": [{"email_index": 0, "is_job_related": true, "category": "", "application_id": null, '
            '"company": "", "job": "", "suggested_status": null, "interview_date": null, "summary": ""}]}\n'
            "Include exactly one result per email, using its email_index."
        ),
    },
}


@contextmanager
def use_prompts_path(path: str | None) -> Iterator[None]:
    """Make :func:`render_system_prompt` read this overrides file inside the ``with`` block.

    A context variable (not a global) so concurrent requests and jobs of different users
    never see each other's prompts; worker threads must be started with a copied context.
    """
    token = _prompts_path.set(path)
    try:
        yield
    finally:
        _prompts_path.reset(token)


def _load_overrides(path: str | None) -> dict[str, str]:
    """Return valid custom prompts; no path, a missing or a corrupt file means "no overrides"."""
    if path is None:
        return {}
    file_path = Path(path)
    if not file_path.exists():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items() if key in PROMPT_DEFINITIONS and isinstance(value, str)}


def _save_overrides(overrides: dict[str, str], path: str) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json.dumps(overrides, indent=2, ensure_ascii=False), encoding="utf-8")


def list_prompts(path: str) -> list[dict[str, Any]]:
    """Return every prompt with its current content, default and whether it is customised."""
    overrides = _load_overrides(path)
    return [
        {
            "key": key,
            "label": definition["label"],
            "description": definition["description"],
            "placeholders": definition["placeholders"],
            "content": overrides.get(key, definition["default"]),
            "default": definition["default"],
            "output_format": definition["output_format"],
            "is_custom": key in overrides,
        }
        for key, definition in PROMPT_DEFINITIONS.items()
    ]


def save_prompts(updates: dict[str, str | None], path: str) -> list[dict[str, Any]]:
    """Save custom prompt texts. ``None`` or the default text resets a prompt.

    Raises:
        KeyError: An unknown prompt key was given (nothing is saved in that case).
    """
    overrides = _load_overrides(path)
    for key, content in updates.items():
        if key not in PROMPT_DEFINITIONS:
            raise KeyError(f"Unknown prompt: {key}")
        if content is None or content == PROMPT_DEFINITIONS[key]["default"]:
            overrides.pop(key, None)
        else:
            overrides[key] = content
    _save_overrides(overrides, path)
    return list_prompts(path)


def render_system_prompt(key: str, **variables: Any) -> str:
    """Build the final system prompt: (custom or default) text + placeholders + output format."""
    definition = PROMPT_DEFINITIONS[key]
    text = _load_overrides(_prompts_path.get()).get(key, definition["default"])
    # Plain replace (not str.format) so LaTeX braces in the prompt are left alone.
    for name, value in variables.items():
        text = text.replace("{" + name + "}", str(value))
    return text.rstrip() + "\n\n" + definition["output_format"]
