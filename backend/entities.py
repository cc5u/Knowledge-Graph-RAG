"""Assemble the full record for one resolved entity.

The pipeline splits an entity's story across three files, none of which is
individually enough to render a note:

    output/entity_resolution/resolved_entities.json  title, tags, members, relations
    output/extractor/<doc_id>.json                   the note bodies
    output/ingest/<doc_id>.json                      the OCR'd source text

This module performs the join so the API can answer "tell me everything about
this entity" in one request.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from backend.config import Settings

# Image blocks carry no text and tables do not survive flattening into a plain
# excerpt, so the quoted passage is built from prose blocks only.
_EXCERPT_KINDS = {"text"}
_EXCERPT_CHAR_LIMIT = 1500

# doc_ids are content hashes; anything else is not a document we wrote.
_SAFE_DOC_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


class EntityNotFoundError(LookupError):
    pass


class PageImageNotFoundError(LookupError):
    pass


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _iter_concepts(extractor_dir: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every extracted concept in the corpus, paired with its source filename."""
    for path in sorted(extractor_dir.glob("*.json")):
        document = _read_json(path)
        if not document:
            continue
        filename = document.get("source_filename", "")
        for section in document.get("sections", []):
            for concept in section.get("concepts", []):
                yield filename, concept


def _source_excerpt(ingest_dir: Path, pages_by_doc: dict[str, set[int]]) -> str:
    """The OCR'd text of the pages this entity's notes were drawn from."""
    parts: list[str] = []
    for doc_id, pages in sorted(pages_by_doc.items()):
        if not pages:
            continue
        manifest = _read_json(ingest_dir / f"{doc_id}.json")
        if not manifest:
            continue
        parts.extend(
            text
            for block in manifest.get("blocks", [])
            if block.get("page_number") in pages
            and block.get("kind") in _EXCERPT_KINDS
            and (text := (block.get("text") or "").strip())
        )

    excerpt = "\n\n".join(parts)
    if len(excerpt) > _EXCERPT_CHAR_LIMIT:
        excerpt = excerpt[:_EXCERPT_CHAR_LIMIT].rstrip() + "…"
    return excerpt


def _page_images(
    ingest_dir: Path,
    pages_by_doc: dict[str, set[int]],
) -> list[dict[str, Any]]:
    """Descriptors for the rendered page scans behind an entity's notes."""
    images: list[dict[str, Any]] = []
    for doc_id, pages in sorted(pages_by_doc.items()):
        manifest = _read_json(ingest_dir / f"{doc_id}.json")
        if not manifest:
            continue
        source_filename = manifest.get("source_filename", "")
        by_number = {
            page.get("page_number"): page for page in manifest.get("pages", [])
        }
        for number in sorted(pages):
            page = by_number.get(number)
            if not page or not page.get("image_path"):
                continue
            images.append(
                {
                    "doc_id": doc_id,
                    "source_filename": source_filename,
                    "page_number": number,
                    "width": page.get("width") or 0,
                    "height": page.get("height") or 0,
                }
            )
    return images


def page_image_path(doc_id: str, page_number: int, settings: Settings) -> Path:
    """
    Resolve one rendered page to a file on disk.

    The manifest records an absolute path written by the worker, which is only
    valid if the worker and the API agree on the output directory. Rebuilding
    the path from `ingest_dir` and the stored *basename* keeps this working
    when they don't, and means a manifest can never point the API at a file
    outside the output tree.
    """
    if not _SAFE_DOC_ID.fullmatch(doc_id):
        raise PageImageNotFoundError(doc_id)

    manifest = _read_json(settings.ingest_dir / f"{doc_id}.json")
    if not manifest:
        raise PageImageNotFoundError(doc_id)

    page = next(
        (
            item
            for item in manifest.get("pages", [])
            if item.get("page_number") == page_number
        ),
        None,
    )
    if not page or not page.get("image_path"):
        raise PageImageNotFoundError(f"{doc_id}:{page_number}")

    root = settings.ingest_dir.resolve()
    candidate = (root / doc_id / Path(page["image_path"]).name).resolve()
    if not candidate.is_file() or root not in candidate.parents:
        raise PageImageNotFoundError(f"{doc_id}:{page_number}")
    return candidate


def build_entity_detail(entity_id: str, settings: Settings) -> dict[str, Any]:
    manifest = _read_json(settings.entity_resolution_manifest)
    if not manifest:
        raise EntityNotFoundError(entity_id)

    entities = manifest.get("entities", [])
    entity = next((item for item in entities if item.get("entity_id") == entity_id), None)
    if entity is None:
        raise EntityNotFoundError(entity_id)

    members = set(entity.get("member_concept_ids", []))
    concepts = [
        {**concept, "source_filename": filename}
        for filename, concept in _iter_concepts(settings.extractor_dir)
        if concept.get("concept_id") in members
    ]

    titles = {item.get("entity_id"): item.get("title", "") for item in entities}
    related: list[dict[str, str]] = []
    seen: set[str] = set()
    for relation in manifest.get("relations", []):
        source = relation.get("source_entity_id")
        target = relation.get("target_entity_id")
        if source == entity_id:
            other = target
        elif target == entity_id:
            other = source
        else:
            continue
        if other and other not in seen and other in titles:
            seen.add(other)
            related.append({"entity_id": other, "title": titles[other]})

    pages_by_doc: dict[str, set[int]] = {}
    for concept in concepts:
        doc_id = concept.get("source_doc_id", "")
        pages_by_doc.setdefault(doc_id, set()).update(concept.get("source_pages") or [])

    return {
        "entity_id": entity_id,
        "title": entity.get("title", ""),
        "tags": entity.get("tags", []),
        "concepts": concepts,
        "related": related,
        "source_excerpt": _source_excerpt(settings.ingest_dir, pages_by_doc),
        "page_images": _page_images(settings.ingest_dir, pages_by_doc),
    }
