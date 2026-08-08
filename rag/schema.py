from typing import Literal

from pydantic import BaseModel

Status = Literal["ok", "error"]


class Citation(BaseModel):
    concept_id: str
    title: str
    source_doc_id: str
    source_pages: list[int]
    entity_id: str | None = None
    distance: float | None
    via_graph: bool = False


class RagAnswer(BaseModel):
    question: str
    answer: str
    citations: list[Citation] = []
    status: Status = "ok"
    error: str | None = None
    graph_expansion_note: str | None = None
