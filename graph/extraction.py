from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ollama import Client
from pydantic import ValidationError

from embeddings.chroma_store import load_chunks
from model_config import GENERATION_MODEL
from .naming import entity_id, normalize_entity_name
from .schema import KnowledgeGraphExtraction


SYSTEM_PROMPT = """You extract a small, precise knowledge graph from course material.
Use only facts explicitly supported by the supplied chunk. Do not add outside facts.
Prefer meaningful domain entities over generic words. Merge aliases within the chunk.
Entity names must be human-readable phrases with normal spaces and capitalization,
copied from the chunk. Never format entity names as UPPER_SNAKE_CASE.
Every relationship source and target must exactly match an entity name in entities.
Use entity types: CONCEPT, PERSON, METHOD, EQUATION, DATASET, ORGANIZATION,
LOCATION, EVENT, or OTHER. Use concise UPPER_SNAKE_CASE relationship labels.
Prioritize the knowledge needed to understand the course material. Return at most
12 important entities and at most 15 well-supported relationships; omit incidental
names, slide furniture, and weak or redundant connections. Keep descriptions and
relationship evidence concise.
For equation-heavy chunks, represent a complete formula as one EQUATION entity
with a short plain-language name. Never copy or repeat raw LaTeX in entity names,
descriptions, or relationship evidence. Keep each description and evidence phrase
under 25 words.
Return JSON matching the supplied schema and no other text."""
RETRY_INSTRUCTION = """Your previous response was incomplete or invalid JSON.
Return only one complete JSON object matching the schema. Prefer fewer entities
and relationships if necessary so the object is complete. Do not copy raw LaTeX;
describe equations briefly in plain language."""


def _relation_label(value: str) -> str:
    label = re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_").upper()
    return label or "RELATED_TO"


def _completed_chunk_ids(output_path: Path) -> set[str]:
    if not output_path.exists():
        return set()

    completed: set[str] = set()
    for line_number, line in enumerate(output_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            completed.add(json.loads(line)["chunk_id"])
        except (json.JSONDecodeError, KeyError) as exc:
            raise ValueError(f"Invalid JSONL at {output_path}:{line_number}") from exc
    return completed


def _validate_endpoints(extraction: KnowledgeGraphExtraction) -> KnowledgeGraphExtraction:
    entity_names = {entity.name for entity in extraction.entities}
    relationships = [
        relationship.model_copy(
            update={"relation": _relation_label(relationship.relation)}
        )
        for relationship in extraction.relationships
        if relationship.source in entity_names and relationship.target in entity_names
    ]
    return extraction.model_copy(update={"relationships": relationships})


def extract_chunk(client: Client, model: str, chunk: dict[str, Any]) -> dict[str, Any]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Source: {chunk['source_file']}\n"
                f"Pages: {chunk.get('pages', [])}\n"
                f"Section: {' > '.join(chunk.get('section_path', []))}\n\n"
                f"CHUNK TEXT:\n{chunk['text']}"
            ),
        },
    ]
    parsed = None
    last_error: ValidationError | None = None
    for attempt in range(2):
        attempt_messages = messages
        if attempt:
            attempt_messages = [
                *messages,
                {"role": "user", "content": RETRY_INSTRUCTION},
            ]
        response = client.chat(
            model=model,
            messages=attempt_messages,
            format=KnowledgeGraphExtraction.model_json_schema(),
            think=False,
            options={
                "temperature": 0,
                "num_ctx": 8192,
                "num_predict": 1000 if not attempt else 1600,
            },
        )
        try:
            parsed = KnowledgeGraphExtraction.model_validate_json(
                response.message.content
            )
            break
        except ValidationError as error:
            last_error = error
    if parsed is None:
        raise RuntimeError(
            f"Model returned invalid graph JSON for chunk {chunk['id']} "
            "after 2 attempts"
        ) from last_error
    parsed = _validate_endpoints(parsed)
    entity_ids = {
        entity.name: entity_id(entity.name)
        for entity in parsed.entities
    }
    entities = [
        {
            "id": entity_ids[entity.name],
            "normalized_name": normalize_entity_name(entity.name),
            **entity.model_dump(),
        }
        for entity in parsed.entities
    ]
    relationships = [
        {
            "source_id": entity_ids[relationship.source],
            "target_id": entity_ids[relationship.target],
            **relationship.model_dump(),
        }
        for relationship in parsed.relationships
    ]
    return {
        "schema_version": 2 if chunk.get("parent_note_id") else 1,
        "chunk_id": chunk["id"],
        "document_id": chunk["document_id"],
        "parent_note_id": chunk.get("parent_note_id"),
        "source_file": chunk["source_file"],
        "pages": chunk.get("pages", []),
        "section_path": chunk.get("section_path", []),
        "model": model,
        "entities": entities,
        "relationships": relationships,
    }


def extract_knowledge(
    chunks_path: Path,
    output_path: Path,
    model: str = GENERATION_MODEL,
    host: str = "http://localhost:11434",
    limit: int | None = None,
    resume: bool = True,
) -> dict[str, int | str]:
    """Extract graph-ready JSONL, checkpointing after every successful chunk."""

    artifact = load_chunks(chunks_path)
    chunks = artifact["chunks"]
    completed = _completed_chunk_ids(output_path) if resume else set()
    pending = [chunk for chunk in chunks if chunk["id"] not in completed]
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        pending = pending[:limit]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if resume else "w"
    client = Client(host=host)
    written = 0

    with output_path.open(mode, encoding="utf-8") as output_file:
        for chunk in pending:
            record = extract_chunk(client, model, chunk)
            output_file.write(json.dumps(record, ensure_ascii=False) + "\n")
            output_file.flush()
            written += 1
            print(
                f"[{written}/{len(pending)}] {chunk['id']}: "
                f"{len(record['entities'])} entities, "
                f"{len(record['relationships'])} relationships"
            )

    return {
        "processed_this_run": written,
        "previously_completed": len(completed),
        "remaining": max(0, len(chunks) - len(completed) - written),
        "output": str(output_path),
        "model": model,
    }
