"""Pydantic models for the ``/api/inbox`` endpoints."""

from datetime import date, datetime

from pydantic import BaseModel


class InboxStatusOut(BaseModel):
    configured: bool
    address: str
    lookback_days: int


class SyncResultOut(BaseModel):
    scanned: int
    analyzed: int
    new_suggestions: int
    ignored: int


class SyncJobStatusOut(BaseModel):
    status: str
    result: SyncResultOut | None = None
    error: str | None = None


class EmailSuggestionOut(BaseModel):
    id: int
    from_address: str
    subject: str
    received_at: datetime | None = None
    snippet: str
    category: str
    application_id: int | None = None
    app_company: str | None = None
    app_job: str | None = None
    app_status: str | None = None
    company: str
    job: str
    suggested_status: str | None = None
    interview_date: date | None = None
    summary: str
    state: str


class AcceptSuggestionRequest(BaseModel):
    application_id: int | None = None
    status: str | None = None
    create_new: bool = False


class AcceptSuggestionOut(BaseModel):
    application_id: int
