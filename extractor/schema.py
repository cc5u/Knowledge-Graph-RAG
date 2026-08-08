from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Status = Literal["ok", "error"]
DocStatus = Literal["ok", "partial", "error"]


class ConceptNoteDraft(BaseModel):
    concept_id: str
    title: str
    body: str
    tags: list[str]
    source_doc_id: str
    source_pages: list[int]


class SectionExtractionResult(BaseModel):
    heading: str
    status: Status
    error: str | None = None
    raw_model_output: str | None = None
    concepts: list[ConceptNoteDraft]


class ExtractionManifest(BaseModel):
    doc_id: str
    source_ingest_manifest: str
    source_content_hash: str
    source_filename: str
    model: str
    extracted_at: datetime
    sections: list[SectionExtractionResult]
    status: DocStatus
    error: str | None = None
