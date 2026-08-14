from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(description="Exact chunk ID from the supplied context")
    source_file: str = Field(description="Exact source filename from the context")
    pages: list[int] = Field(min_length=1, description="Supporting PDF page numbers")
    claim: str = Field(min_length=1, description="The answer claim supported by this source")


class GroundedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1)
    insufficient_evidence: bool
    citations: list[Citation] = Field(default_factory=list)
