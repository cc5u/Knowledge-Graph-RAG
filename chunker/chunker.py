from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
TOKEN_RE = re.compile(r"\S+")


def estimate_tokens(text: str) -> int:
    """Return a dependency-free token estimate suitable for chunk sizing."""

    return len(TOKEN_RE.findall(text))


def load_parsed_document(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    required = {"source_file", "pages"}
    missing = required.difference(document)

    if missing:
        raise ValueError(
            f"Parsed document is missing fields: {', '.join(sorted(missing))}"
        )

    return document


def _document_id(source_file: str) -> str:
    digest = hashlib.sha256(source_file.encode("utf-8")).hexdigest()[:12]
    return f"doc_{digest}"


def _split_long_text(text: str, maximum_tokens: int) -> list[str]:
    words = text.split()
    return [
        " ".join(words[start : start + maximum_tokens])
        for start in range(0, len(words), maximum_tokens)
    ]


def _make_chunk(
    document_id: str,
    source_file: str,
    sequence: int,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    text = "\n\n".join(item["text"] for item in items).strip()
    pages = sorted({item["page_number"] for item in items})
    section_path = next(
        (item["section_path"] for item in reversed(items) if item["section_path"]),
        [],
    )
    identity = f"{document_id}:{sequence}:{text}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]

    return {
        "id": f"{document_id}_chunk_{sequence:05d}_{digest}",
        "document_id": document_id,
        "source_file": source_file,
        "sequence": sequence,
        "text": text,
        "token_count": estimate_tokens(text),
        "character_count": len(text),
        "pages": pages,
        "section_path": section_path,
        "block_refs": [
            {
                "page_number": item["page_number"],
                "block_index": item["block_index"],
                "type": item["type"],
            }
            for item in items
        ],
    }


def _chunk_legacy_document(
    parsed_document: dict[str, Any],
    maximum_tokens: int = 500,
    minimum_tokens: int = 100,
) -> dict[str, Any]:
    """Group parsed blocks without crossing a section boundary when possible."""

    if maximum_tokens < 1:
        raise ValueError("maximum_tokens must be positive")
    if minimum_tokens < 0 or minimum_tokens > maximum_tokens:
        raise ValueError("minimum_tokens must be between 0 and maximum_tokens")

    source_file = parsed_document["source_file"]
    document_id = _document_id(source_file)
    headings_by_level: dict[int, str] = {}
    items: list[dict[str, Any]] = []

    for page in parsed_document["pages"]:
        for block in page.get("blocks", []):
            text = block.get("text", "").strip()
            if not text:
                continue

            if block.get("type") == "heading":
                level = max(1, int(block.get("heading_level") or 1))
                headings_by_level = {
                    heading_level: heading
                    for heading_level, heading in headings_by_level.items()
                    if heading_level < level
                }
                headings_by_level[level] = text

            section_path = [
                headings_by_level[heading_level]
                for heading_level in sorted(headings_by_level)
            ]

            pieces = (
                _split_long_text(text, maximum_tokens)
                if estimate_tokens(text) > maximum_tokens
                else [text]
            )
            for piece in pieces:
                items.append(
                    {
                        "text": piece,
                        "page_number": int(page["page_number"]),
                        "block_index": int(block["block_index"]),
                        "type": block.get("type", "paragraph"),
                        "section_path": section_path,
                    }
                )

    chunks: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    current_tokens = 0

    def flush() -> None:
        nonlocal current, current_tokens
        if current:
            chunks.append(
                _make_chunk(document_id, source_file, len(chunks), current)
            )
        current = []
        current_tokens = 0

    for item in items:
        item_tokens = estimate_tokens(item["text"])
        starts_section = item["type"] == "heading"

        if current and starts_section and current_tokens >= minimum_tokens:
            flush()
        elif current and current_tokens + item_tokens > maximum_tokens:
            flush()

        current.append(item)
        current_tokens += item_tokens

    flush()

    return {
        "schema_version": SCHEMA_VERSION,
        "document_id": document_id,
        "source_file": source_file,
        "page_count": parsed_document.get("page_count", len(parsed_document["pages"])),
        "chunk_count": len(chunks),
        "chunking": {
            "strategy": "section_aware_blocks",
            "maximum_tokens": maximum_tokens,
            "minimum_tokens": minimum_tokens,
            "token_counting": "whitespace_estimate",
        },
        "chunks": chunks,
    }


def chunk_document(
    parsed_document: dict[str, Any],
    maximum_tokens: int = 500,
    minimum_tokens: int = 100,
    *,
    parent_max_tokens: int = 1200,
    embedding_model: str = "BAAI/bge-small-en-v1.5",
    merge_peers: bool = True,
) -> dict[str, Any]:
    """Dispatch to Docling or the legacy section-aware chunker."""

    if "docling_document" in parsed_document:
        from .docling_chunker import chunk_docling_document

        return chunk_docling_document(
            parsed_document,
            maximum_tokens=maximum_tokens,
            parent_max_tokens=parent_max_tokens,
            embedding_model=embedding_model,
            merge_peers=merge_peers,
        )

    return _chunk_legacy_document(
        parsed_document,
        maximum_tokens,
        minimum_tokens,
    )


def write_chunks(chunked_document: dict[str, Any], output_directory: Path) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    stem = Path(chunked_document["source_file"]).stem
    json_path = output_directory / f"{stem}.chunks.json"
    markdown_path = output_directory / f"{stem}.chunks.md"

    json_path.write_text(
        json.dumps(chunked_document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    markdown_sections: list[str] = []
    notes = chunked_document.get("notes", [])
    if notes:
        markdown_sections.append("# Parent note source units")
        for note in notes:
            metadata = (
                f"<!-- note_id: {note['id']} | pages: "
                f"{','.join(map(str, note['pages']))} | segments: "
                f"{','.join(note['segment_ids'])} -->"
            )
            markdown_sections.append(
                f"## {note['title']}\n\n{metadata}\n\n{note['text']}"
            )
        markdown_sections.append("# Retrieval segments")

    for chunk in chunked_document["chunks"]:
        metadata = (
            f"<!-- chunk_id: {chunk['id']} | pages: "
            f"{','.join(map(str, chunk['pages']))}"
            + (
                f" | parent_note_id: {chunk['parent_note_id']}"
                if chunk.get("parent_note_id")
                else ""
            )
            + " -->"
        )
        markdown_sections.append(f"{metadata}\n\n{chunk['text']}")

    markdown_path.write_text(
        "\n\n---\n\n".join(markdown_sections) + "\n",
        encoding="utf-8",
    )
    return json_path, markdown_path
