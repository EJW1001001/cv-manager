from datetime import datetime
from typing import Any

from pydantic import BaseModel


class DocumentsOut(BaseModel):
    base_document: str
    characteristics_document: str


class DocumentsUpdate(BaseModel):
    base_document: str
    characteristics_document: str


class DocumentPreviewRequest(BaseModel):
    source: str


class GenerateRequest(BaseModel):
    job_description: str
    admissibility_percent: int = 30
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


class JobCreated(BaseModel):
    job_id: str
