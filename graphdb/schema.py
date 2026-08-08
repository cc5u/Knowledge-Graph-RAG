from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Kind = Literal["entity", "concept_membership", "relation"]
Status = Literal["ok", "error"]


class WriteOutcome(BaseModel):
    id: str
    kind: Kind
    error: str | None = None


class GraphRebuildResult(BaseModel):
    generated_at: datetime
    entity_count: int = 0
    concept_count: int = 0
    relation_count: int = 0
    entities_written: int = 0
    concepts_written: int = 0
    relations_written: int = 0
    outcomes: list[WriteOutcome] = []
    status: Status = "ok"
    error: str | None = None
