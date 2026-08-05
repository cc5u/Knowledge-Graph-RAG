from dataclasses import dataclass
from datetime import datetime, timezone

import yaml

from extractor.schema import ConceptNoteDraft
from notes.hashing import compute_content_hash

_REQUIRED_FRONTMATTER_FIELDS = {
    "concept_id",
    "title",
    "tags",
    "source_doc_id",
    "source_pages",
    "generated_at",
    "generated_content_hash",
}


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


def split_frontmatter(text: str) -> tuple[str, str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    frontmatter_yaml = text[4:end]
    body = text[end + 5 :]
    return frontmatter_yaml, body


def parse_note(text: str) -> ParsedNote | None:
    split = split_frontmatter(text)
    if split is None:
        return None
    frontmatter_yaml, body = split

    try:
        data = yaml.safe_load(frontmatter_yaml)
    except yaml.YAMLError:
        return None

    if not isinstance(data, dict) or not _REQUIRED_FRONTMATTER_FIELDS.issubset(data.keys()):
        return None

    try:
        return ParsedNote(
            concept_id=data["concept_id"],
            title=data["title"],
            tags=list(data["tags"]),
            source_doc_id=data["source_doc_id"],
            source_pages=list(data["source_pages"]),
            generated_at=datetime.fromisoformat(data["generated_at"]),
            generated_content_hash=data["generated_content_hash"],
            body=body,
        )
    except (TypeError, ValueError):
        return None


def _render_body(concept: ConceptNoteDraft) -> str:
    return f"# {concept.title}\n\n{concept.body}\n"


def render_note(concept: ConceptNoteDraft, generated_at: datetime | None = None) -> tuple[str, str]:
    generated_at = generated_at or datetime.now(timezone.utc)
    body = _render_body(concept)
    content_hash = compute_content_hash(
        concept_id=concept.concept_id,
        title=concept.title,
        tags=concept.tags,
        source_doc_id=concept.source_doc_id,
        source_pages=concept.source_pages,
        body_text=body,
    )
    frontmatter = {
        "concept_id": concept.concept_id,
        "title": concept.title,
        "tags": concept.tags,
        "source_doc_id": concept.source_doc_id,
        "source_pages": concept.source_pages,
        "generated_at": generated_at.isoformat(),
        "generated_content_hash": content_hash,
    }
    frontmatter_yaml = yaml.safe_dump(
        frontmatter, allow_unicode=True, sort_keys=False, default_flow_style=False
    )
    text = f"---\n{frontmatter_yaml}---\n{body}"
    return text, content_hash
