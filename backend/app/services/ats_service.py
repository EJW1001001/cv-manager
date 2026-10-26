import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from psycopg.types.json import Jsonb

from Database.queries import (
    DELETE_RESUME_DRAFT,
    GET_DRAFT_MESSAGES,
    GET_RESUME_DRAFT,
    INSERT_DRAFT_MESSAGE,
    INSERT_RESUME_DRAFT,
    UPDATE_RESUME_DRAFT,
)
from ai import cancellation, deepseek_client
from ai.knowledge_base import (
    load_base_document,
    load_characteristics_document,
    save_base_document,
    save_characteristics_document,
)
from ai.latex_compiler import compile_latex
from ai.resume_renderer import output_paths, render_docx

PROFILE_PATH = "storage/profile.json"
BASE_DOCUMENT_PREVIEW_PDF = "storage/generated_resumes/_base_document_preview.pdf"


def render_base_document_preview(source):
    compile_latex(source, BASE_DOCUMENT_PREVIEW_PDF)
    return BASE_DOCUMENT_PREVIEW_PDF


def _load_personal_information():
    try:
        with open(PROFILE_PATH, "r", encoding="utf-8") as file:
            data = json.load(file)
    except Exception:
        return {}

    info = data.get("personal_information") or {}
    location = ", ".join(
        part for part in [info.get("city"), info.get("province"), info.get("country")] if part
    )
    return {
        "full_name": info.get("full_name", ""),
        "email": info.get("email") or info.get("personal_email", ""),
        "phone": info.get("phone", ""),
        "location": location,
        "linkedin_url": info.get("linkedin_url", ""),
        "github_url": info.get("github_url", ""),
    }


def get_documents():
    return {
        "base_document": load_base_document(),
        "characteristics_document": load_characteristics_document(),
    }


def save_documents(base_document, characteristics_document):
    save_base_document(base_document)
    save_characteristics_document(characteristics_document)
    return get_documents()


def _load_resume_json(value):
    # SQLite stores the JSONB column as TEXT, so decode it back to a dict.
    if isinstance(value, str):
        return json.loads(value) if value.strip() else {}
    return value or {}


def _row_to_draft(db, row):
    messages = db.fetch_all(GET_DRAFT_MESSAGES, (row["id"],))
    resume_json = _load_resume_json(row["resume_json"])
    return {
        "id": row["id"],
        "job_description": row["job_description"],
        "admissibility_percent": row["admissibility_percent"],
        "resume_json": resume_json,
        "resume_latex": row["resume_latex"] or "",
        "pdf_path": row["pdf_path"] or "",
        "docx_path": row["docx_path"] or "",
        "ats_score": resume_json.get("ats_score"),
        "messages": messages,
    }


def get_draft(db, draft_id):
    row = db.fetch_one(GET_RESUME_DRAFT, (draft_id,))
    if not row:
        return None
    return _row_to_draft(db, row)


def discard_draft(db, draft_id):
    db.execute(DELETE_RESUME_DRAFT, (draft_id,))


def _run_in_parallel(first, second):
    # The JSON (for the .docx) and LaTeX flows are independent DeepSeek calls of several
    # minutes each, so run them side by side. Workers inherit the job's stop event.
    event = cancellation.current_event()

    def bound(fn):
        def run():
            cancellation.bind(event)
            return fn()
        return run

    pool = ThreadPoolExecutor(max_workers=2)
    try:
        first_future = pool.submit(bound(first))
        second_future = pool.submit(bound(second))
        return first_future.result(), second_future.result()
    finally:
        # On failure, don't block on the other call; its result is simply discarded.
        pool.shutdown(wait=False, cancel_futures=True)


def generate_draft(db, job_description, admissibility_percent, discard_draft_id=None):
    base_document = load_base_document()
    characteristics_document = load_characteristics_document()

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    pdf_path, docx_path = output_paths("draft", timestamp)

    resume_json, (latex, ats_score, keywords) = _run_in_parallel(
        lambda: deepseek_client.generate_resume(
            job_description, base_document, characteristics_document, admissibility_percent
        ),
        lambda: deepseek_client.generate_tailored_resume(
            job_description, base_document, characteristics_document, admissibility_percent, pdf_path
        ),
    )
    resume_json["ats_score"] = ats_score
    resume_json["keywords"] = keywords
    render_docx(resume_json, docx_path)

    personal = _load_personal_information()
    if personal.get("full_name"):
        resume_json["personal_information"] = personal

    cancellation.check()
    row = db.execute_returning(
        INSERT_RESUME_DRAFT,
        (job_description, admissibility_percent, Jsonb(resume_json), latex, pdf_path, docx_path, None),
    )
    # Only replace the previous draft once the new one exists, so stopping or failing keeps it.
    if discard_draft_id is not None:
        discard_draft(db, discard_draft_id)
    return row["id"]


def refine_draft(db, draft_id, instruction):
    try:
        return _refine_draft(db, draft_id, instruction)
    except cancellation.Cancelled:
        # Close the chat turn so the user's message does not look unanswered.
        db.execute(INSERT_DRAFT_MESSAGE, (draft_id, "assistant", "Stopped — no changes were made to the resume."))
        raise


def _refine_draft(db, draft_id, instruction):
    row = db.fetch_one(GET_RESUME_DRAFT, (draft_id,))
    if not row:
        raise ValueError("Draft not found")

    resume_json = _load_resume_json(row["resume_json"])
    latex = row["resume_latex"]
    job_description = row["job_description"]
    admissibility_percent = row["admissibility_percent"]

    base_document = load_base_document()
    characteristics_document = load_characteristics_document()

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    pdf_path, docx_path = output_paths(draft_id, timestamp)

    (new_resume, _), (new_latex, assistant_message, ats_score, keywords) = _run_in_parallel(
        lambda: deepseek_client.refine_resume(
            resume_json, instruction, base_document, characteristics_document, admissibility_percent
        ),
        lambda: deepseek_client.refine_tailored_resume(
            latex, instruction, job_description, characteristics_document, admissibility_percent, pdf_path
        ),
    )
    new_resume["ats_score"] = ats_score
    new_resume["keywords"] = keywords
    render_docx(new_resume, docx_path)

    cancellation.check()
    db.execute(
        UPDATE_RESUME_DRAFT,
        (job_description, admissibility_percent, Jsonb(new_resume), new_latex, pdf_path, docx_path, None, draft_id),
    )
    db.execute(INSERT_DRAFT_MESSAGE, (draft_id, "assistant", assistant_message))
    return draft_id


def add_user_message(db, draft_id, content):
    db.execute(INSERT_DRAFT_MESSAGE, (draft_id, "user", content))
