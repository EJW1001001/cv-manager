"""``/api/inbox`` routes: Gmail sync job and the review queue of email suggestions."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from ..deps import current_user, get_db
from ..schemas.ats import JobCreated
from ..schemas.inbox import (
    AcceptSuggestionOut,
    AcceptSuggestionRequest,
    EmailSuggestionOut,
    InboxStatusOut,
    SyncJobStatusOut,
)
from ..services import inbox_service, job_runner

router = APIRouter(prefix="/api/inbox", tags=["inbox"], dependencies=[Depends(current_user)])


@router.get("/status", response_model=InboxStatusOut)
def get_status(db=Depends(get_db), user=Depends(current_user)):
    """Whether Gmail is configured for this user, and the lookback window."""
    return inbox_service.get_status(db, user)


@router.post("/sync", response_model=JobCreated)
def sync(db=Depends(get_db), user=Depends(current_user)):
    """Start a background inbox sync. 400 if Gmail is not configured for this user."""
    if not inbox_service.get_status(db, user)["configured"]:
        raise HTTPException(
            status_code=400,
            detail="Gmail is not configured. Add GMAIL_ADDRESS and GMAIL_APP_PASSWORD to the .env file.",
        )
    return {"job_id": job_runner.start_job(inbox_service.sync_inbox, db, user["id"], owner=user["id"])}


@router.get("/jobs/{job_id}", response_model=SyncJobStatusOut)
def sync_status(job_id: str, user=Depends(current_user)):
    """Poll a sync job."""
    job = job_runner.get_job(job_id, user["id"])
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"status": job["status"], "result": job["result"], "error": job["error"]}


@router.post("/jobs/{job_id}/cancel", status_code=204)
def cancel_sync(job_id: str, user=Depends(current_user)):
    """Stop a running sync job."""
    if not job_runner.cancel_job(job_id, user["id"]):
        raise HTTPException(status_code=404, detail="Job not found")


@router.get("/suggestions", response_model=list[EmailSuggestionOut])
def list_suggestions(
    view: Literal["pending", "history"] = "pending", db=Depends(get_db), user=Depends(current_user)
):
    """List pending suggestions or the accepted/dismissed history."""
    return inbox_service.list_suggestions(db, user["id"], view)


@router.post("/suggestions/{suggestion_id}/accept", response_model=AcceptSuggestionOut)
def accept(
    suggestion_id: int, payload: AcceptSuggestionRequest, db=Depends(get_db), user=Depends(current_user)
):
    """Apply a suggestion. 404 if missing, 409 if it was already handled."""
    try:
        application_id = inbox_service.accept_suggestion(
            db, user["id"], suggestion_id, payload.application_id, payload.status, payload.create_new
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"application_id": application_id}


@router.post("/suggestions/{suggestion_id}/dismiss", status_code=204)
def dismiss(suggestion_id: int, db=Depends(get_db), user=Depends(current_user)):
    """Dismiss a suggestion without changing any application."""
    try:
        inbox_service.dismiss_suggestion(db, user["id"], suggestion_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
