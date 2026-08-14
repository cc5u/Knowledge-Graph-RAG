from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DomainJobStatus = Literal[
    "queued",
    "running",
    "succeeded",
    "partial",
    "failed",
    "canceled",
]


class UploadReceipt(BaseModel):
    filename: str
    size_bytes: int


class JobCreated(BaseModel):
    job_id: str
    status: Literal["queued"] = "queued"
    files: list[UploadReceipt]
    status_url: str
    events_url: str


class ProgressEvent(BaseModel):
    id: int
    timestamp: str
    status: DomainJobStatus
    stage: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class JobStatusResponse(BaseModel):
    job_id: str
    status: DomainJobStatus
    rq_status: str
    stage: str
    message: str
    files: list[UploadReceipt] = Field(default_factory=list)
    events: list[ProgressEvent] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None
    enqueued_at: str | None = None
    started_at: str | None = None
    ended_at: str | None = None


class ConceptDetail(BaseModel):
    concept_id: str
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    source_doc_id: str = ""
    source_pages: list[int] = Field(default_factory=list)
    source_filename: str = ""


class RelatedEntity(BaseModel):
    entity_id: str
    title: str


class PageImage(BaseModel):
    """A rendered scan of one source page, fetchable from /api/v1/pages."""

    doc_id: str
    source_filename: str = ""
    page_number: int
    width: int = 0
    height: int = 0


class EntityDetailResponse(BaseModel):
    entity_id: str
    title: str
    tags: list[str] = Field(default_factory=list)
    concepts: list[ConceptDetail] = Field(default_factory=list)
    related: list[RelatedEntity] = Field(default_factory=list)
    source_excerpt: str = ""
    page_images: list[PageImage] = Field(default_factory=list)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    n_results: int = Field(default=5, ge=1, le=20)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
