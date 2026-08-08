from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Relation = Literal["same_entity", "related", "unrelated"]
Status = Literal["ok", "error"]


class PairJudgment(BaseModel):
    concept_id_a: str
    concept_id_b: str
    relation: Relation
    reason: str | None = None
    error: str | None = None


class ResolvedEntity(BaseModel):
    entity_id: str
    title: str
    tags: list[str]
    member_concept_ids: list[str]
    source_doc_ids: list[str]


class EntityRelation(BaseModel):
    source_entity_id: str
    target_entity_id: str
    relation_type: Literal["related_to"] = "related_to"
    evidence_concept_ids: list[tuple[str, str]]


class EntityResolutionManifest(BaseModel):
    generated_at: datetime
    model: str
    note_count: int
    candidate_pair_count: int
    judged_pair_count: int
    cached_judgment_count: int = 0
    entities: list[ResolvedEntity]
    relations: list[EntityRelation]
    judgments: list[PairJudgment]
    skipped_files: list[str] = []
    extractor_content_hash: str | None = None
    status: Status = "ok"
    error: str | None = None
