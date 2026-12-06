from datetime import datetime
from typing import Literal

from pydantic import BaseModel

DocumentStatus = Literal["indexing", "ready", "failed", "retired"]


class DocumentVersion(BaseModel):
    id: int
    filename: str
    sha256: str
    size_bytes: int
    status: DocumentStatus
    chunk_count: int
    error: str | None
    uploaded_at: datetime


class DocumentInfo(BaseModel):
    id: int
    name: str
    active_version: DocumentVersion | None
    latest_version: DocumentVersion


class Citation(BaseModel):
    id: str
    document_id: int
    document_name: str
    version_id: int
    filename: str
    page_number: int | None
    section: str | None
    line_start: int | None
    line_end: int | None
    passage: str
    distance: float


class SearchResults(BaseModel):
    citations: list[Citation]
