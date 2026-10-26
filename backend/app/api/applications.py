"""``/api/applications`` routes: CRUD for tracked applications, resume files, AI pre-fill."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ai.deepseek_client import DeepSeekError

from ..deps import get_db
from ..schemas.application import (
    ApplicationCreate,
    ApplicationDraftOut,
    ApplicationOut,
    ApplicationUpdate,
    ResumeAttached,
)
from ..services import application_assistant, application_service

router = APIRouter(prefix="/api/applications", tags=["applications"])


@router.post("/analyze", response_model=ApplicationDraftOut)
def analyze_application(
    job_description: str = Form(""),
    job_url: str = Form(""),
    file: UploadFile | None = File(None),
):
    """Pre-fill the Add Application form from a posting (and optional CV) with DeepSeek.

    Nothing is saved. 400 for bad input, 502 when DeepSeek fails.
    """
    cv_filename, cv_bytes = None, None
    if file is not None and file.filename:
        cv_filename, cv_bytes = file.filename, file.file.read()
    try:
        return application_assistant.analyze(job_description, job_url, cv_filename, cv_bytes)
    except application_assistant.AssistantInputError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except DeepSeekError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("", response_model=list[ApplicationOut])
def list_applications(db=Depends(get_db)):
    """List all applications, newest ``date_sent`` first."""
    return application_service.list_applications(db)


@router.post("", response_model=ApplicationOut, status_code=201)
async def create_application(
    company: str = Form(...),
    job: str = Form(...),
    status: str = Form("In Progress"),
    job_description: str = Form(""),
    skills_have: str = Form(""),
    skills_missing: str = Form(""),
    job_url: str = Form(""),
    interest_level: int = Form(5),
    ats_score: int | None = Form(None),
    keyword_match: int = Form(0),
    notes: str = Form(""),
    file: UploadFile | None = File(None),
    db=Depends(get_db),
):
    """Create an application (multipart form, optional resume file). ``date_sent`` = today."""
    payload = ApplicationCreate(
        company=company,
        job=job,
        status=status,
        job_description=job_description,
        skills_have=skills_have,
        skills_missing=skills_missing,
        job_url=job_url,
        interest_level=interest_level,
        ats_score=ats_score,
        keyword_match=keyword_match,
        notes=notes,
    )

    filename = None
    file_bytes = None
    file_type = None
    if file is not None and file.filename:
        filename = file.filename
        file_bytes = await file.read()
        file_type = Path(filename).suffix.lstrip(".").lower() or "unknown"

    return application_service.create_application(
        db, payload, filename=filename, file_bytes=file_bytes, file_type=file_type
    )


@router.get("/{application_id}", response_model=ApplicationOut)
def get_application(application_id: int, db=Depends(get_db)):
    """Return one application or 404."""
    application = application_service.get_application(db, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@router.put("/{application_id}", response_model=ApplicationOut)
def update_application(application_id: int, payload: ApplicationUpdate, db=Depends(get_db)):
    """Replace an application's fields; 404 if it does not exist."""
    application = application_service.update_application(db, application_id, payload)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@router.delete("/{application_id}", status_code=204)
def delete_application(application_id: int, db=Depends(get_db)):
    """Delete an application and its resume file if no other record uses it."""
    if not application_service.delete_application(db, application_id):
        raise HTTPException(status_code=404, detail="Application not found")


@router.get("/{application_id}/resume")
def download_resume(application_id: int, db=Depends(get_db)):
    """Serve the linked resume inline (opens in the browser's PDF viewer)."""
    application = application_service.get_application(db, application_id)
    if not application or not application.get("resume_filepath"):
        raise HTTPException(status_code=404, detail="No resume linked to this application")

    filepath = Path(application["resume_filepath"])
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Resume file is missing on disk")

    return FileResponse(
        filepath,
        filename=application.get("resume_filename") or filepath.name,
        content_disposition_type="inline",
    )


@router.post("/{application_id}/resume", response_model=ResumeAttached)
async def upload_resume(application_id: int, file: UploadFile, db=Depends(get_db)):
    """Store an uploaded resume and link it to the application."""
    application = application_service.get_application(db, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    file_bytes = await file.read()
    file_type = Path(file.filename or "").suffix.lstrip(".").lower() or "unknown"
    return application_service.attach_resume(db, application_id, file.filename, file_bytes, file_type)
