import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from extractor.schema import ExtractionManifest


@dataclass
class ParsedNote:
    concept_id: str
    title: str
    tags: list[str]
    source_doc_id: str
    source_pages: list[int]
    generated_at: datetime
    generated_content_hash: str
    body: str


def compute_content_hash(
    concept_id: str,
    title: str,
    tags: list[str],
    source_doc_id: str,
    source_pages: list[int],
    body_text: str,
) -> str:
    payload = json.dumps(
        {
            "concept_id": concept_id,
            "title": title,
            "tags": tags,
            "source_doc_id": source_doc_id,
            "source_pages": source_pages,
            "body": body_text,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_concepts(extractor_dir: Path) -> tuple[list[ParsedNote], list[str]]:
    notes: list[ParsedNote] = []
    skipped_files: list[str] = []
    for path in sorted(Path(extractor_dir).glob("*.json")):
        try:
            manifest = ExtractionManifest.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValidationError, ValueError):
            skipped_files.append(path.name)
            continue
        for section in manifest.sections:
            if section.status != "ok":
                continue
            for concept in section.concepts:
                notes.append(
                    ParsedNote(
                        concept_id=concept.concept_id,
                        title=concept.title,
                        tags=concept.tags,
                        source_doc_id=concept.source_doc_id,
                        source_pages=concept.source_pages,
                        generated_at=manifest.extracted_at,
                        generated_content_hash=compute_content_hash(
                            concept_id=concept.concept_id,
                            title=concept.title,
                            tags=concept.tags,
                            source_doc_id=concept.source_doc_id,
                            source_pages=concept.source_pages,
                            body_text=concept.body,
                        ),
                        body=concept.body,
                    )
                )
    return notes, skipped_files
