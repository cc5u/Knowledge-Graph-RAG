from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["ok", "error"]


class Citation(BaseModel):
    concept_id: str
    title: str
    source_doc_id: str
    source_pages: list[int]
    entity_id: str | None = None
    distance: float | None
    via_graph: bool = False


class RetrievedContext(BaseModel):
    concept_id: str
    title: str
    content: str
    source_doc_id: str
    source_pages: list[int]
    entity_id: str | None = None
    distance: float | None = None
    rank: int
    via_graph: bool = False


class RagTiming(BaseModel):
    retrieval_seconds: float = 0.0
    graph_seconds: float = 0.0
    generation_seconds: float = 0.0
    total_seconds: float = 0.0


class RagTrace(BaseModel):
    use_graph: bool
    vector_contexts: list[RetrievedContext] = Field(default_factory=list)
    graph_contexts: list[RetrievedContext] = Field(default_factory=list)
    timing: RagTiming = Field(default_factory=RagTiming)


class RagAnswer(BaseModel):
    question: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    used_source_ids: list[str] = Field(default_factory=list)
    status: Status = "ok"
    error: str | None = None
    graph_expansion_note: str | None = None
    trace: RagTrace | None = None
