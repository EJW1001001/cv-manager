from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ai.latex_compiler import LatexCompileError

from ..deps import get_db
from ..schemas.ats import (
    ChatRequest,
    DocumentPreviewRequest,
    DocumentsOut,
    DocumentsUpdate,
    DraftOut,
    GenerateRequest,
    JobCreated,
    JobStatusOut,
)
from ..services import ats_service, job_runner

router = APIRouter(prefix="/api/ats", tags=["ats"])


@router.get("/documents", response_model=DocumentsOut)
def get_documents():
    return ats_service.get_documents()


@router.put("/documents", response_model=DocumentsOut)
def update_documents(payload: DocumentsUpdate):
    return ats_service.save_documents(payload.base_document, payload.characteristics_document)


@router.post("/documents/base/preview")
def compile_base_document_preview(payload: DocumentPreviewRequest):
    try:
        ats_service.render_base_document_preview(payload.source)
    except LatexCompileError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"ok": True}


@router.get("/documents/base/preview.pdf")
def get_base_document_preview():
    filepath = Path(ats_service.BASE_DOCUMENT_PREVIEW_PDF)
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="No preview compiled yet")
    return FileResponse(filepath, filename="base_document_preview.pdf", content_disposition_type="inline")


@router.post("/generate", response_model=JobCreated)
def generate(payload: GenerateRequest, db=Depends(get_db)):
    if not payload.job_description.strip():
        raise HTTPException(status_code=400, detail="Job description is required.")

    job_id = job_runner.start_job(
        ats_service.generate_draft,
        db,
        payload.job_description,
        payload.admissibility_percent,
        discard_draft_id=payload.discard_draft_id,
    )
    return {"job_id": job_id}


@router.get("/jobs/{job_id}", response_model=JobStatusOut)
def get_job(job_id: str):
    job = job_runner.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job["status"] == "succeeded":
        return {"status": "succeeded", "draft_id": job["result"], "error": None}
    if job["status"] == "failed":
        return {"status": "failed", "draft_id": None, "error": job["error"]}
    return {"status": "running", "draft_id": None, "error": None}


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: int, db=Depends(get_db)):
    draft = ats_service.get_draft(db, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return draft


@router.delete("/drafts/{draft_id}", status_code=204)
def discard_draft(draft_id: int, db=Depends(get_db)):
    ats_service.discard_draft(db, draft_id)


@router.post("/drafts/{draft_id}/chat", response_model=JobCreated)
def chat(draft_id: int, payload: ChatRequest, db=Depends(get_db)):
    instruction = payload.instruction.strip()
    if not instruction:
        raise HTTPException(status_code=400, detail="Instruction is required.")

    draft = ats_service.get_draft(db, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    ats_service.add_user_message(db, draft_id, instruction)
    job_id = job_runner.start_job(ats_service.refine_draft, db, draft_id, instruction)
    return {"job_id": job_id}


@router.get("/drafts/{draft_id}/pdf")
def download_pdf(draft_id: int, db=Depends(get_db)):
    draft = ats_service.get_draft(db, draft_id)
    if not draft or not draft.get("pdf_path"):
        raise HTTPException(status_code=404, detail="No PDF available for this draft")

    filepath = Path(draft["pdf_path"])
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="PDF file is missing on disk")

    company = (draft["resume_json"].get("company") or "resume").replace(" ", "_")
    return FileResponse(filepath, filename=f"{company}_resume.pdf", content_disposition_type="inline")


@router.get("/drafts/{draft_id}/docx")
def download_docx(draft_id: int, db=Depends(get_db)):
    draft = ats_service.get_draft(db, draft_id)
    if not draft or not draft.get("docx_path"):
        raise HTTPException(status_code=404, detail="No DOCX available for this draft")

    filepath = Path(draft["docx_path"])
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="DOCX file is missing on disk")

    company = (draft["resume_json"].get("company") or "resume").replace(" ", "_")
    return FileResponse(filepath, filename=f"{company}_resume.docx", content_disposition_type="inline")
