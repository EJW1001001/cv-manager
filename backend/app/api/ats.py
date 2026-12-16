"""``/api/ats`` routes for the Resume Generator.

Generation and chat refinement take minutes, so they run as background jobs: ``POST``
returns a ``job_id`` and the frontend polls ``GET /jobs/{id}`` until it finishes.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ai import prompts as prompt_store
from ai.latex_compiler import LatexCompileError

from ..deps import current_user, get_db
from ..schemas.ats import (
    ChatRequest,
    DocumentPreviewRequest,
    DocumentsOut,
    DocumentsUpdate,
    DraftOut,
    GenerateRequest,
    JobCreated,
    JobStatusOut,
    PromptOut,
    PromptsUpdate,
)
from ..services import ats_service, job_runner, profile_service, user_storage

router = APIRouter(prefix="/api/ats", tags=["ats"], dependencies=[Depends(current_user)])

# Generating or refining a resume is stopped (and nothing saved) after this long.
ATS_JOB_TIME_LIMIT_SECONDS = 8 * 60



def resume_pdf_filename(db, user_id: int) -> str:
    """Download name for generated PDFs: "<Full Name> CV.pdf" from the profile.

    Previously hard-coded to the author's name; now anyone who clones the repo gets
    their own name (or a neutral fallback when no profile is filled in).
    """
    name = profile_service.full_name(db, user_id)
    return f"{name} CV.pdf" if name else "Resume.pdf"


@router.get("/documents", response_model=DocumentsOut)
def get_documents(user=Depends(current_user)):
    """Return the user's LaTeX template and characteristics document."""
    return ats_service.get_documents(user["id"])


@router.put("/documents", response_model=DocumentsOut)
def update_documents(payload: DocumentsUpdate, user=Depends(current_user)):
    """Save both knowledge-base documents (autosaved by the Documents tab)."""
    return ats_service.save_documents(user["id"], payload.base_document, payload.characteristics_document)


@router.get("/prompts", response_model=list[PromptOut])
def get_prompts(user=Depends(current_user)):
    """List the system prompts with their defaults and the user's current overrides."""
    return prompt_store.list_prompts(user_storage.prompts_path(user["id"]))


@router.put("/prompts", response_model=list[PromptOut])
def update_prompts(payload: PromptsUpdate, user=Depends(current_user)):
    """Save custom prompts; ``null`` resets one to its default. 400 on an unknown key."""
    try:
        return prompt_store.save_prompts(payload.prompts, user_storage.prompts_path(user["id"]))
    except KeyError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/documents/base/preview")
def compile_base_document_preview(payload: DocumentPreviewRequest, user=Depends(current_user)):
    """Compile the LaTeX template with Tectonic; the PDF is then fetched separately."""
    try:
        ats_service.render_base_document_preview(user["id"], payload.source)
    except LatexCompileError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"ok": True}


@router.get("/documents/base/preview.pdf")
def get_base_document_preview(user=Depends(current_user)):
    """Serve the user's last compiled template preview."""
    filepath = Path(user_storage.base_document_preview_path(user["id"]))
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="No preview compiled yet")
    return FileResponse(filepath, filename="base_document_preview.pdf", content_disposition_type="inline")


@router.post("/generate", response_model=JobCreated)
def generate(payload: GenerateRequest, db=Depends(get_db), user=Depends(current_user)):
    """Start a background job that generates a new tailored draft."""
    if not payload.job_description.strip():
        raise HTTPException(status_code=400, detail="Job description is required.")

    job_id = job_runner.start_job(
        ats_service.generate_draft,
        db,
        user["id"],
        payload.job_description,
        payload.admissibility_percent,
        discard_draft_id=payload.discard_draft_id,
        owner=user["id"],
        time_limit=ATS_JOB_TIME_LIMIT_SECONDS,
    )
    return {"job_id": job_id}


@router.get("/jobs/{job_id}", response_model=JobStatusOut)
def get_job(job_id: str, user=Depends(current_user)):
    """Poll a generate/chat job. Jobs live in memory, so 404 after a server restart."""
    job = job_runner.get_job(job_id, user["id"])
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    timing = {"started_at": job.get("started_at"), "time_limit_seconds": job.get("time_limit")}
    if job["status"] == "succeeded":
        return {"status": "succeeded", "draft_id": job["result"], "error": None, **timing}
    if job["status"] == "failed":
        return {"status": "failed", "draft_id": None, "error": job["error"], **timing}
    if job["status"] == "cancelled":
        return {"status": "cancelled", "draft_id": None, "error": None, **timing}
    return {"status": "running", "draft_id": None, "error": None, **timing}


@router.post("/jobs/{job_id}/cancel", status_code=204)
def cancel_job(job_id: str, user=Depends(current_user)):
    """Stop a running job at its next cancellation checkpoint."""
    if not job_runner.cancel_job(job_id, user["id"]):
        raise HTTPException(status_code=404, detail="Job not found")


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: int, db=Depends(get_db), user=Depends(current_user)):
    """Return a draft with LaTeX, JSON, score and chat history."""
    draft = ats_service.get_draft(db, user["id"], draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return draft


@router.delete("/drafts/{draft_id}", status_code=204)
def discard_draft(draft_id: int, db=Depends(get_db), user=Depends(current_user)):
    """Delete one of the user's drafts."""
    ats_service.discard_draft(db, user["id"], draft_id)


@router.post("/drafts/{draft_id}/chat", response_model=JobCreated)
def chat(draft_id: int, payload: ChatRequest, db=Depends(get_db), user=Depends(current_user)):
    """Record a chat instruction and start a background job that applies it."""
    instruction = payload.instruction.strip()
    if not instruction:
        raise HTTPException(status_code=400, detail="Instruction is required.")

    draft = ats_service.get_draft(db, user["id"], draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    ats_service.add_user_message(db, user["id"], draft_id, instruction)
    job_id = job_runner.start_job(
        ats_service.refine_draft, db, user["id"], draft_id, instruction,
        owner=user["id"], time_limit=ATS_JOB_TIME_LIMIT_SECONDS,
    )
    return {"job_id": job_id}


@router.get("/drafts/{draft_id}/pdf")
def download_pdf(draft_id: int, db=Depends(get_db), user=Depends(current_user)):
    """Serve a draft's compiled PDF inline."""
    draft = ats_service.get_draft(db, user["id"], draft_id)
    if not draft or not draft.get("pdf_path"):
        raise HTTPException(status_code=404, detail="No PDF available for this draft")

    filepath = Path(draft["pdf_path"])
    if not user_storage.is_within_user_dir(filepath, user["id"]):
        raise HTTPException(status_code=404, detail="No PDF available for this draft")
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="PDF file is missing on disk")

    return FileResponse(filepath, filename=resume_pdf_filename(db, user["id"]), content_disposition_type="inline")
