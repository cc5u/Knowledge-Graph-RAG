from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 2
DEFAULT_TOKENIZER_MODEL = "BAAI/bge-small-en-v1.5"
# Backward-compatible alias: this controls chunk sizing only, not vector embeddings.
DEFAULT_EMBEDDING_MODEL = DEFAULT_TOKENIZER_MODEL


def _document_id(source_file: str) -> str:
    digest = hashlib.sha256(source_file.encode("utf-8")).hexdigest()[:12]
    return f"doc_{digest}"


def _stable_id(
    document_id: str,
    kind: str,
    sequence: int,
    text: str,
) -> str:
    identity = f"{document_id}:{kind}:{sequence}:{text}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"{document_id}_{kind}_{sequence:05d}_{digest}"


def _chunk_provenance(chunk: Any) -> tuple[list[int], list[dict[str, Any]]]:
    pages: set[int] = set()
    element_refs: list[dict[str, Any]] = []

    for item in chunk.meta.doc_items:
        item_pages = sorted(
            {
                int(prov.page_no)
                for prov in item.prov
            }
        )
        pages.update(item_pages)
        element_refs.append(
            {
                "element_id": item.self_ref,
                "type": item.label.value,
                "pages": item_pages,
            }
        )

    return sorted(pages), element_refs


def _make_segment(
    chunk: Any,
    contextualized_text: str,
    document_id: str,
    source_file: str,
    sequence: int,
    token_count: int,
) -> dict[str, Any]:
    pages, element_refs = _chunk_provenance(chunk)
    raw_text = chunk.text.strip()
    section_path = list(chunk.meta.headings or [])
    segment_id = _stable_id(
        document_id,
        "segment",
        sequence,
        contextualized_text,
    )

    return {
        "id": segment_id,
        "document_id": document_id,
        "parent_note_id": None,
        "source_file": source_file,
        "sequence": sequence,
        "text": contextualized_text,
        "raw_text": raw_text,
        "token_count": token_count,
        "character_count": len(contextualized_text),
        "pages": pages,
        "section_path": section_path,
        "element_refs": element_refs,
        "block_refs": [
            {
                "page_number": (
                    element["pages"][0]
                    if element["pages"]
                    else None
                ),
                "element_id": element["element_id"],
                "type": element["type"],
            }
            for element in element_refs
        ],
    }


def _parent_text(
    section_path: list[str],
    segments: list[dict[str, Any]],
) -> str:
    body = "\n\n".join(
        segment["raw_text"]
        for segment in segments
        if segment["raw_text"]
    ).strip()
    heading = " > ".join(section_path).strip()
    if heading and body:
        return f"{heading}\n\n{body}"
    return heading or body


def _make_note(
    document_id: str,
    source_file: str,
    sequence: int,
    segments: list[dict[str, Any]],
    count_tokens: Any,
) -> dict[str, Any]:
    section_path = list(segments[0]["section_path"])
    text = _parent_text(section_path, segments)
    note_id = _stable_id(document_id, "note", sequence, text)
    pages = sorted(
        {
            page
            for segment in segments
            for page in segment["pages"]
        }
    )
    element_refs: list[dict[str, Any]] = []
    seen_element_ids: set[str] = set()
    for segment in segments:
        for element in segment["element_refs"]:
            if element["element_id"] in seen_element_ids:
                continue
            seen_element_ids.add(element["element_id"])
            element_refs.append(element)

    for segment in segments:
        segment["parent_note_id"] = note_id

    return {
        "id": note_id,
        "document_id": document_id,
        "source_file": source_file,
        "sequence": sequence,
        "title": (
            section_path[-1]
            if section_path
            else f"{Path(source_file).stem} - Note {sequence + 1}"
        ),
        "text": text,
        "token_count": count_tokens(text),
        "character_count": len(text),
        "pages": pages,
        "section_path": section_path,
        "segment_ids": [
            segment["id"]
            for segment in segments
        ],
        "element_refs": element_refs,
    }


def _build_note_units(
    segments: list[dict[str, Any]],
    parent_max_tokens: int,
    count_tokens: Any,
) -> list[dict[str, Any]]:
    if parent_max_tokens < 1:
        raise ValueError("parent_max_tokens must be positive")
    if not segments:
        return []

    notes: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal current
        if current:
            notes.append(
                _make_note(
                    current[0]["document_id"],
                    current[0]["source_file"],
                    len(notes),
                    current,
                    count_tokens,
                )
            )
        current = []

    for segment in segments:
        candidate = [*current, segment]
        same_section = (
            not current
            or segment["section_path"] == current[0]["section_path"]
        )
        candidate_text = _parent_text(
            list(segment["section_path"]),
            candidate,
        )
        fits = count_tokens(candidate_text) <= parent_max_tokens

        if current and (not same_section or not fits):
            flush()
        current.append(segment)

    flush()
    return notes


def chunk_docling_document(
    parsed_document: dict[str, Any],
    *,
    maximum_tokens: int = 350,
    parent_max_tokens: int = 1200,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    merge_peers: bool = True,
) -> dict[str, Any]:
    """Create parent note units and retrieval segments from Docling JSON."""

    if maximum_tokens < 1:
        raise ValueError("maximum_tokens must be positive")
    if parent_max_tokens < maximum_tokens:
        raise ValueError(
            "parent_max_tokens must be at least maximum_tokens"
        )
    if "docling_document" not in parsed_document:
        raise ValueError("Parsed artifact does not contain a Docling document")

    from docling.chunking import HybridChunker
    from docling_core.transforms.chunker.tokenizer.huggingface import (
        HuggingFaceTokenizer,
    )
    from docling_core.types.doc import DoclingDocument
    from transformers import AutoTokenizer

    document = DoclingDocument.model_validate(
        parsed_document["docling_document"]
    )
    pretrained_tokenizer = AutoTokenizer.from_pretrained(embedding_model)
    tokenizer = HuggingFaceTokenizer(
        tokenizer=pretrained_tokenizer,
        max_tokens=maximum_tokens,
    )
    chunker = HybridChunker(
        tokenizer=tokenizer,
        repeat_table_header=True,
        merge_peers=merge_peers,
        omit_header_on_overflow=True,
    )

    source_file = parsed_document["source_file"]
    document_id = _document_id(source_file)
    segments: list[dict[str, Any]] = []

    for sequence, chunk in enumerate(chunker.chunk(document)):
        contextualized_text = chunker.contextualize(chunk).strip()
        if not contextualized_text:
            continue
        token_count = tokenizer.count_tokens(contextualized_text)
        segment = _make_segment(
            chunk,
            contextualized_text,
            document_id,
            source_file,
            sequence,
            token_count,
        )
        segment["over_token_limit"] = token_count > maximum_tokens
        segments.append(segment)

    notes = _build_note_units(
        segments,
        parent_max_tokens,
        tokenizer.count_tokens,
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "document_id": document_id,
        "source_file": source_file,
        "page_count": parsed_document.get(
            "page_count",
            len(document.pages),
        ),
        "note_count": len(notes),
        "chunk_count": len(segments),
        "oversized_chunk_count": sum(
            bool(segment["over_token_limit"])
            for segment in segments
        ),
        "chunking": {
            "strategy": "docling_hybrid_parent_child",
            "embedding_model": embedding_model,
            "maximum_tokens": maximum_tokens,
            "parent_max_tokens": parent_max_tokens,
            "token_counting": "embedding_model_tokenizer",
            "merge_peers": merge_peers,
            "repeat_table_header": True,
            "omit_header_on_overflow": True,
        },
        "notes": notes,
        "chunks": segments,
    }
