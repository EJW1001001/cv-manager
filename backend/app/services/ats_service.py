"""Resume Generator ("ATS") workflows: knowledge-base documents, drafts and chat refinement.

A *draft* is one tailored resume for one job description. Generating or refining it runs
two independent DeepSeek flows in parallel:

* the LaTeX flow (``deepseek_client.generate_tailored_resume``), which produces the PDF via
  Tectonic, shortens it to one page and scores it against the job description, and
* the structured-JSON flow (``deepseek_client.generate_resume``), stored with the draft.

Both functions are run inside :mod:`backend.app.services.job_runner` background jobs, so
they call :func:`ai.cancellation.check` before saving anything: a stopped or timed-out
job never leaves a half-written draft behind.
"""

import contextvars
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from psycopg.types.json import Jsonb

from ai import cancellation, deepseek_client, prompts
from ai.knowledge_base import (
    load_base_document,
    load_characteristics_document,
    save_base_document,
    save_characteristics_document,
)
from ai.latex_compiler import compile_latex
from ai.resume_renderer import output_path
from Database.queries import (
    DELETE_RESUME_DRAFT,
    GET_DRAFT_MESSAGES,
    GET_RESUME_DRAFT,
    INSERT_DRAFT_MESSAGE,
    INSERT_RESUME_DRAFT,
    UPDATE_RESUME_DRAFT,
)

from . import profile_service, user_storage

T = TypeVar("T")
U = TypeVar("U")


def render_base_document_preview(user_id: int, source: str) -> str:
    """Compile the user's LaTeX template so the Documents tab can preview it.

    Raises:
        ai.latex_compiler.LatexCompileError: Tectonic is missing or the source is invalid.
    """
    preview_path = user_storage.base_document_preview_path(user_id)
    Path(preview_path).parent.mkdir(parents=True, exist_ok=True)
    compile_latex(source, preview_path)
    return preview_path


def _load_personal_information(db, user_id: int) -> dict[str, str]:
    """Return contact details from the profile in the resume-JSON shape, or ``{}``.

    These override whatever the LLM extracted, so name/email/phone in the stored resume always
    match the profile exactly.
    """
    try:
        data = profile_service.load_profile(db, user_id)
    except profile_service.ProfileError:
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


def get_documents(user_id: int) -> dict[str, str]:
    """Return the user's LaTeX template and Markdown characteristics document."""
    return {
        "base_document": load_base_document(user_storage.base_document_path(user_id)),
        "characteristics_document": load_characteristics_document(
            user_storage.characteristics_document_path(user_id)
        ),
    }


def save_documents(user_id: int, base_document: str, characteristics_document: str) -> dict[str, str]:
    """Overwrite both of the user's knowledge-base documents and return the saved versions."""
    save_base_document(base_document, user_storage.base_document_path(user_id))
    save_characteristics_document(
        characteristics_document, user_storage.characteristics_document_path(user_id)
    )
    return get_documents(user_id)


def _load_resume_json(value: Any) -> dict[str, Any]:
    # SQLite stores the JSONB column as TEXT, so decode it back to a dict.
    if isinstance(value, str):
        return json.loads(value) if value.strip() else {}
    return value or {}


def _row_to_draft(db, user_id: int, row: dict[str, Any]) -> dict[str, Any]:
    """Shape a ``resume_drafts`` row plus its chat messages for ``DraftOut``."""
    messages = db.fetch_all(GET_DRAFT_MESSAGES, (row["id"], user_id))
    resume_json = _load_resume_json(row["resume_json"])
    return {
        "id": row["id"],
        "job_description": row["job_description"],
        "admissibility_percent": row["admissibility_percent"],
        "resume_json": resume_json,
        "resume_latex": row["resume_latex"] or "",
        "pdf_path": row["pdf_path"] or "",
        "ats_score": resume_json.get("ats_score"),
        "messages": messages,
    }


def get_draft(db, user_id: int, draft_id: int) -> dict[str, Any] | None:
    """Return one of the user's drafts with its chat history, or ``None``."""
    row = db.fetch_one(GET_RESUME_DRAFT, (draft_id, user_id))
    if not row:
        return None
    return _row_to_draft(db, user_id, row)


def discard_draft(db, user_id: int, draft_id: int) -> None:
    """Delete a draft (its chat messages cascade). The PDF is left on disk."""
    db.execute(DELETE_RESUME_DRAFT, (draft_id, user_id))


def _run_in_parallel(first: Callable[[], T], second: Callable[[], U]) -> tuple[T, U]:
    # The JSON and LaTeX flows are independent DeepSeek calls of several
    # minutes each, so run them side by side. Workers inherit the job's stop event and a
    # copy of its context (which carries the user's custom-prompts path).
    event = cancellation.current_event()

    def bound(fn):
        context = contextvars.copy_context()

        def run():
            cancellation.bind(event)
            return fn()
        return lambda: context.run(run)

    pool = ThreadPoolExecutor(max_workers=2)
    try:
        first_future = pool.submit(bound(first))
        second_future = pool.submit(bound(second))
        return first_future.result(), second_future.result()
    finally:
        # On failure, don't block on the other call; its result is simply discarded.
        pool.shutdown(wait=False, cancel_futures=True)


def generate_draft(
    db, user_id: int, job_description: str, admissibility_percent: int, discard_draft_id: int | None = None
) -> int:
    """Generate a new tailored draft and return its id.

    Args:
        db: The shared :class:`Database.database.Database`.
        user_id: Owner of the draft; selects the knowledge-base documents, prompts and files.
        job_description: Target job posting text.
        admissibility_percent: 0-100; how far the LLM may go beyond the knowledge base.
        discard_draft_id: Previous draft to delete, but only once the new one is saved.

    Raises:
        ai.deepseek_client.DeepSeekError: The LLM call or LaTeX compilation failed.
        ai.cancellation.Cancelled: The user stopped the job or it timed out.
    """
    with prompts.use_prompts_path(user_storage.prompts_path(user_id)):
        return _generate_draft(db, user_id, job_description, admissibility_percent, discard_draft_id)


def _generate_draft(
    db, user_id: int, job_description: str, admissibility_percent: int, discard_draft_id: int | None
) -> int:
    documents = get_documents(user_id)
    base_document = documents["base_document"]
    characteristics_document = documents["characteristics_document"]

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    pdf_path = output_path("draft", timestamp, user_storage.resumes_dir(user_id))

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

    # Stamp the profile's contact details so they match the ones in later chat refinements
    # (which start from this saved JSON).
    personal = _load_personal_information(db, user_id)
    if personal.get("full_name"):
        resume_json["personal_information"] = personal

    cancellation.check()
    row = db.execute_returning(
        INSERT_RESUME_DRAFT,
        (user_id, job_description, admissibility_percent, Jsonb(resume_json), latex, pdf_path, None),
    )
    # Only replace the previous draft once the new one exists, so stopping or failing keeps it.
    if discard_draft_id is not None:
        discard_draft(db, user_id, discard_draft_id)
    return row["id"]


def refine_draft(db, user_id: int, draft_id: int, instruction: str) -> int:
    """Apply a chat instruction to a draft (both LaTeX and JSON) and return its id.

    On cancellation an assistant message is still recorded, so the chat never shows an
    unanswered user turn.
    """
    try:
        with prompts.use_prompts_path(user_storage.prompts_path(user_id)):
            return _refine_draft(db, user_id, draft_id, instruction)
    except cancellation.Cancelled:
        # Close the chat turn so the user's message does not look unanswered.
        db.execute(
            INSERT_DRAFT_MESSAGE,
            ("assistant", "Stopped — no changes were made to the resume.", draft_id, user_id),
        )
        raise


def _refine_draft(db, user_id: int, draft_id: int, instruction: str) -> int:
    row = db.fetch_one(GET_RESUME_DRAFT, (draft_id, user_id))
    if not row:
        raise ValueError("Draft not found")

    resume_json = _load_resume_json(row["resume_json"])
    latex = row["resume_latex"]
    job_description = row["job_description"]
    admissibility_percent = row["admissibility_percent"]

    documents = get_documents(user_id)
    base_document = documents["base_document"]
    characteristics_document = documents["characteristics_document"]

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    pdf_path = output_path(draft_id, timestamp, user_storage.resumes_dir(user_id))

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

    cancellation.check()
    db.execute(
        UPDATE_RESUME_DRAFT,
        (job_description, admissibility_percent, Jsonb(new_resume), new_latex, pdf_path, None, draft_id, user_id),
    )
    db.execute(INSERT_DRAFT_MESSAGE, ("assistant", assistant_message, draft_id, user_id))
    return draft_id


def add_user_message(db, user_id: int, draft_id: int, content: str) -> None:
    """Record the user's chat instruction before the refine job starts (own drafts only)."""
    db.execute(INSERT_DRAFT_MESSAGE, ("user", content, draft_id, user_id))
