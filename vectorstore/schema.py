from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Status = Literal["ok", "error"]


class VectorstoreResult(BaseModel):
    generated_at: datetime
    note_count: int
    indexed_count: int
    reembedded_count: int = 0
    skipped_files: list[str] = []
    failed_concept_ids: list[str] = []
    status: Status = "ok"
    error: str | None = None


class SearchResult(BaseModel):
    concept_id: str
    title: str
    tags: list[str]
    source_doc_id: str
    source_pages: list[int]
    entity_id: str | None = None
    distance: float | None  # None for results fetched by ID (e.g. graph expansion), not ranked
    content: str
