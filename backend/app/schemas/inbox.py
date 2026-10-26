"""Pydantic models for the ``/api/inbox`` endpoints."""

from datetime import date, datetime

from pydantic import BaseModel


class InboxStatusOut(BaseModel):
    """Whether Gmail credentials are configured; the password is never returned."""

    configured: bool
    address: str
    lookback_days: int


class SyncResultOut(BaseModel):
    """Counters from one sync: emails scanned, sent to the LLM, new suggestions, and non-job emails ignored."""

    scanned: int
    analyzed: int
    new_suggestions: int
    ignored: int


class SyncJobStatusOut(BaseModel):
    """Polling state of an inbox sync job; ``result`` is set once it finishes."""

    status: str
    result: SyncResultOut | None = None
    error: str | None = None


class EmailSuggestionOut(BaseModel):
    """An LLM suggestion derived from one email, with the matched application if any."""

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
    """Apply a suggestion to an existing application or, with ``create_new``, to a new one."""

    application_id: int | None = None
    status: str | None = None
    create_new: bool = False


class AcceptSuggestionOut(BaseModel):
    """The application that was updated or created."""

    application_id: int
