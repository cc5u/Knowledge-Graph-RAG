from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Action = Literal["created", "updated", "unchanged", "skipped_conflict"]
NotesStatus = Literal["ok", "error"]


@dataclass
class ConceptWriteOutcome:
    concept_id: str
    action: Action
    path: Path
    reason: str | None = None


@dataclass
class NotesResult:
    doc_id: str
    status: NotesStatus
    error: str | None = None
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped_conflict: int = 0
    outcomes: list[ConceptWriteOutcome] = field(default_factory=list)
    orphaned_concept_ids: list[str] = field(default_factory=list)


@dataclass
class BatchSummary:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped_conflict: int = 0
    errors: int = 0
    results: list[NotesResult] = field(default_factory=list)
