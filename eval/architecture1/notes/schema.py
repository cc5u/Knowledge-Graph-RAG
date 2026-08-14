from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GroundedPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    segment_ids: list[str] = Field(min_length=1)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class GroundedConcept(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    segment_ids: list[str] = Field(min_length=1)

    @field_validator("name", "explanation")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class GroundedEquation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    segment_ids: list[str] = Field(min_length=1)

    @field_validator("expression", "explanation")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class GeneratedNoteContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    key_points: list[GroundedPoint] = Field(min_length=1, max_length=8)
    concepts: list[GroundedConcept] = Field(
        default_factory=list,
        max_length=10,
    )
    equations: list[GroundedEquation] = Field(
        default_factory=list,
        max_length=6,
    )
    review_questions: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    @field_validator("title", "summary")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("review_questions")
    @classmethod
    def clean_questions(cls, values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]


class GeneratedNoteRecord(BaseModel):
    """Persisted generated note plus source-unit provenance."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    id: str = Field(min_length=1)
    parent_note_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    source_file: str = Field(min_length=1)
    sequence: int = Field(ge=0)
    pages: list[int] = Field(default_factory=list)
    section_path: list[str] = Field(default_factory=list)
    segment_ids: list[str] = Field(min_length=1)
    source_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    model: str = Field(min_length=1)
    content: GeneratedNoteContent
