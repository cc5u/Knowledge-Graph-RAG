from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


DomainJobStatus = Literal[
    "queued", "running", "succeeded", "partial", "failed", "canceled"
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


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    n_results: int = Field(default=5, ge=1, le=20)
    use_graph: bool = True
    include_trace: bool = False
    graph_hops: int = Field(default=1, ge=1, le=2)
    relationship_limit: int = Field(default=50, ge=1, le=200)
    max_relationships: int = Field(default=12, ge=0, le=50)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
