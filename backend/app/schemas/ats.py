"""Pydantic models for the ``/api/ats`` (Resume Generator) endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentsOut(BaseModel):
    base_document: str
    characteristics_document: str


class DocumentsUpdate(BaseModel):
    base_document: str
    characteristics_document: str


class DocumentPreviewRequest(BaseModel):
    source: str


class GenerateRequest(BaseModel):
    """Start a generation. ``discard_draft_id`` is replaced only after success."""

    job_description: str = Field(min_length=1)
    admissibility_percent: int = Field(default=30, ge=0, le=100)
    discard_draft_id: int | None = None


class ChatRequest(BaseModel):
    instruction: str


class DraftMessage(BaseModel):
    id: int
    draft_id: int
    role: str
    content: str
    created_at: datetime


class DraftOut(BaseModel):
    """A tailored resume draft with both representations and its chat history."""

    id: int
    job_description: str
    admissibility_percent: int
    resume_json: dict[str, Any]
    resume_latex: str
    pdf_path: str
    docx_path: str
    ats_score: int | None = None
    messages: list[DraftMessage] = []


class JobStatusOut(BaseModel):
    status: str
    draft_id: int | None = None
    error: str | None = None
    started_at: float | None = None
    time_limit_seconds: float | None = None


class JobCreated(BaseModel):
    job_id: str


class PromptOut(BaseModel):
    key: str
    label: str
    description: str
    placeholders: list[str]
    content: str
    default: str
    output_format: str
    is_custom: bool


class PromptsUpdate(BaseModel):
    """Map of prompt key to new text; ``None`` resets that prompt to its default."""

    prompts: dict[str, str | None]
