from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ollama import Client
from pydantic import ValidationError

from embeddings.chroma_store import load_chunks
from model_config import GENERATION_MODEL
from .schema import GeneratedNoteContent, GeneratedNoteRecord


DEFAULT_NOTE_MODEL = GENERATION_MODEL
SYSTEM_PROMPT = """Create a concise, high-quality study note using only the
supplied parent source unit and its labeled retrieval segments. Do not add outside
knowledge. Preserve important terminology and equations. Every key point, concept,
and equation must cite one or more exact segment IDs from the supplied segments.
Review questions must be answerable from the same source. Return JSON matching the
supplied schema and no other text."""
RETRY_INSTRUCTION = """The previous response was incomplete, invalid, or cited an
unknown segment ID. Return one complete JSON object. Use only the exact segment IDs
shown in the source and prefer fewer items if necessary."""


def _source_hash(note: dict[str, Any]) -> str:
    return hashlib.sha256(note["text"].encode("utf-8")).hexdigest()


def _generated_note_id(parent_note_id: str) -> str:
    digest = hashlib.sha256(parent_note_id.encode("utf-8")).hexdigest()[:16]
    return f"generated_note_{digest}"


def _source_id(source_file: str) -> str:
    normalized = source_file.strip().casefold()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return f"source_{digest}"


def _segments_for_note(
    note: dict[str, Any],
    chunks_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    segment_ids = note.get("segment_ids") or []
    missing = [segment_id for segment_id in segment_ids if segment_id not in chunks_by_id]
    if missing:
        raise ValueError(
            f"Parent note {note['id']} references missing segments: "
            f"{', '.join(missing)}"
        )
    return [chunks_by_id[segment_id] for segment_id in segment_ids]


def _render_source_segments(segments: list[dict[str, Any]]) -> str:
    rendered = []
    for segment in segments:
        rendered.append(
            f"[SEGMENT {segment['id']} | pages {segment.get('pages', [])}]\n"
            f"{segment['text']}"
        )
    return "\n\n".join(rendered)


def _validate_segment_references(
    content: GeneratedNoteContent,
    valid_segment_ids: set[str],
) -> None:
    referenced = {
        segment_id
        for item in [*content.key_points, *content.concepts, *content.equations]
        for segment_id in item.segment_ids
    }
    invalid = sorted(referenced.difference(valid_segment_ids))
    if invalid:
        raise ValueError(
            "Generated note cited unknown segment IDs: "
            + ", ".join(invalid)
        )


def generate_note(
    client: Any,
    model: str,
    note: dict[str, Any],
    segments: list[dict[str, Any]],
) -> dict[str, Any]:
    valid_segment_ids = {segment["id"] for segment in segments}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Source file: {note['source_file']}\n"
                f"Parent title: {note['title']}\n"
                f"Pages: {note.get('pages', [])}\n"
                f"Section: {' > '.join(note.get('section_path', []))}\n\n"
                f"PARENT SOURCE UNIT:\n{note['text']}\n\n"
                f"SOURCE SEGMENTS:\n{_render_source_segments(segments)}"
            ),
        },
    ]
    parsed = None
    last_error: Exception | None = None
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
            format=GeneratedNoteContent.model_json_schema(),
            think=False,
            options={
                "temperature": 0,
                "num_ctx": 32768,
                "num_predict": 2400 if not attempt else 3200,
            },
        )
        try:
            parsed = GeneratedNoteContent.model_validate_json(
                response.message.content
            )
            _validate_segment_references(parsed, valid_segment_ids)
            break
        except (ValidationError, ValueError) as error:
            last_error = error
    if parsed is None:
        raise RuntimeError(
            f"Model returned an invalid generated note for {note['id']} "
            "after 2 attempts"
        ) from last_error

    return GeneratedNoteRecord.model_validate({
        "schema_version": 1,
        "id": _generated_note_id(note["id"]),
        "parent_note_id": note["id"],
        "source_id": _source_id(note["source_file"]),
        "document_id": note["document_id"],
        "source_file": note["source_file"],
        "sequence": note["sequence"],
        "pages": note.get("pages", []),
        "section_path": note.get("section_path", []),
        "segment_ids": note.get("segment_ids", []),
        "source_content_hash": _source_hash(note),
        "model": model,
        "content": parsed,
    }).model_dump()


def load_generated_note_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        1,
    ):
        if not line.strip():
            continue
        try:
            record = GeneratedNoteRecord.model_validate_json(line)
            _validate_segment_references(
                record.content,
                set(record.segment_ids),
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as error:
            raise ValueError(
                f"Invalid generated-note JSONL at {path}:{line_number}"
            ) from error
        records.append(record.model_dump())
    return records


def generate_notes(
    chunks_path: Path,
    output_path: Path,
    model: str = DEFAULT_NOTE_MODEL,
    host: str = "http://localhost:11434",
    limit: int | None = None,
    resume: bool = True,
    client: Any | None = None,
) -> dict[str, int | str]:
    """Generate one grounded note per parent source unit with checkpointing."""

    artifact = load_chunks(chunks_path)
    notes = artifact.get("notes")
    if not isinstance(notes, list):
        raise ValueError(
            "Generated-note input must be a schema-v2 artifact with a notes list"
        )
    chunks_by_id = {chunk["id"]: chunk for chunk in artifact["chunks"]}
    existing = load_generated_note_records(output_path) if resume else []
    completed = {record["parent_note_id"] for record in existing}
    pending = [note for note in notes if note["id"] not in completed]
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        pending = pending[:limit]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if resume else "w"
    ollama_client = client or Client(host=host)
    written = 0
    with output_path.open(mode, encoding="utf-8") as output_file:
        for note in pending:
            segments = _segments_for_note(note, chunks_by_id)
            record = generate_note(ollama_client, model, note, segments)
            output_file.write(json.dumps(record, ensure_ascii=False) + "\n")
            output_file.flush()
            written += 1
            print(f"[{written}/{len(pending)}] {note['id']}: {record['content']['title']}")

    return {
        "processed_this_run": written,
        "previously_completed": len(completed),
        "remaining": max(0, len(notes) - len(completed) - written),
        "output": str(output_path),
        "model": model,
    }


def render_generated_notes(
    records: list[dict[str, Any]],
    output_path: Path,
) -> Path:
    sections = ["# Generated study notes"]
    for record in records:
        content = record["content"]
        metadata = (
            f"<!-- generated_note_id: {record['id']} | parent_note_id: "
            f"{record['parent_note_id']} | pages: "
            f"{','.join(map(str, record['pages']))} | model: {record['model']} -->"
        )
        parts = [
            f"## {content['title']}",
            metadata,
            content["summary"],
            "### Key points",
        ]
        for point in content["key_points"]:
            citations = ", ".join(point["segment_ids"])
            parts.append(f"- {point['text']}  \n  _Segments: {citations}_")
        if content["concepts"]:
            parts.append("### Important concepts")
            for concept in content["concepts"]:
                citations = ", ".join(concept["segment_ids"])
                parts.append(
                    f"- **{concept['name']}**: {concept['explanation']}  \n"
                    f"  _Segments: {citations}_"
                )
        if content["equations"]:
            parts.append("### Equations")
            for equation in content["equations"]:
                citations = ", ".join(equation["segment_ids"])
                parts.append(
                    f"- `{equation['expression']}` — {equation['explanation']}  \n"
                    f"  _Segments: {citations}_"
                )
        if content["review_questions"]:
            parts.append("### Review questions")
            parts.extend(
                f"{index}. {question}"
                for index, question in enumerate(
                    content["review_questions"],
                    1,
                )
            )
        sections.append("\n\n".join(parts))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n\n---\n\n".join(sections) + "\n", encoding="utf-8")
    return output_path
