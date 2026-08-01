from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=120,
        description=(
            "Human-readable entity name copied from the text; preserve spaces "
            "and capitalization and never use snake_case"
        ),
    )
    type: str = Field(
        min_length=1,
        max_length=40,
        description="One of CONCEPT, PERSON, METHOD, EQUATION, DATASET, ORGANIZATION, LOCATION, EVENT, or OTHER",
    )
    description: str = Field(
        default="",
        max_length=240,
        description="Brief grounded description from this chunk",
    )

    @field_validator("name", "type", "description")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class Relationship(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(
        min_length=1,
        max_length=120,
        description="Exact name of a listed entity",
    )
    relation: str = Field(
        min_length=1,
        max_length=80,
        description="Short semantic relationship in UPPER_SNAKE_CASE",
    )
    target: str = Field(
        min_length=1,
        max_length=120,
        description="Exact name of a listed entity",
    )
    evidence: str = Field(
        min_length=1,
        max_length=240,
        description="Short supporting phrase copied or closely paraphrased from the chunk",
    )

    @field_validator("source", "relation", "target", "evidence")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class KnowledgeGraphExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entities: list[Entity] = Field(default_factory=list, max_length=12)
    relationships: list[Relationship] = Field(default_factory=list, max_length=15)
