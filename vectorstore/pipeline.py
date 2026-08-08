import json
from datetime import datetime, timezone
from pathlib import Path

from extractor.loader import ParsedNote, load_concepts
from vectorstore.embeddings import compute_embeddings
from vectorstore.schema import SearchResult, VectorstoreResult
from vectorstore.store import get_client, get_collection

# nomic-embed-text supports an 8192-token context (~8000+ chars for typical English prose), so
# this is a generous defensive cap against a pathological note, not a real truncation limit for
# any note body actually seen in this project's extracted content — unlike the 800-char cap
# entity_resolution/ uses for its MiniLM-based (256-token) dedup embeddings.
_MAX_BODY_CHARS = 8000


def _truncate(text: str, limit: int = _MAX_BODY_CHARS) -> str:
    stripped = text.strip()
    if len(stripped) <= limit:
        return stripped
    return stripped[:limit].rstrip() + "…"


def _embedding_text(note: ParsedNote) -> str:
    return f"{note.title}\n{' '.join(note.tags)}\n{_truncate(note.body)}"


def _encode_list(values: list) -> str:
    return ",".join(str(v) for v in values)


def _decode_str_list(value: str) -> list[str]:
    return value.split(",") if value else []


def _decode_int_list(value: str) -> list[int]:
    return [int(v) for v in value.split(",")] if value else []


def _load_entity_map(entity_resolution_manifest_path: Path | None) -> dict[str, str]:
    # reads resolved_entities.json as plain JSON (a file contract, not a code dependency on
    # entity_resolution/'s internals) — entity linkage is best-effort enrichment, never a hard
    # dependency for this stage.
    if entity_resolution_manifest_path is None:
        return {}
    try:
        data = json.loads(Path(entity_resolution_manifest_path).read_text(encoding="utf-8"))
        return {
            concept_id: entity["entity_id"]
            for entity in data.get("entities", [])
            for concept_id in entity.get("member_concept_ids", [])
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _metadata_for(note: ParsedNote, entity_id: str | None) -> dict:
    return {
        "concept_id": note.concept_id,
        "title": note.title,
        "tags": _encode_list(note.tags),
        "source_doc_id": note.source_doc_id,
        "source_pages": _encode_list(note.source_pages),
        "entity_id": entity_id or "",
        "generated_content_hash": note.generated_content_hash,
    }


def _existing_state(collection) -> dict[str, dict]:
    existing = collection.get(include=["metadatas", "embeddings"])
    return {
        concept_id: {
            "content_hash": metadata.get("generated_content_hash", ""),
            "entity_id": metadata.get("entity_id", ""),
            "embedding": embedding,
        }
        for concept_id, metadata, embedding in zip(
            existing["ids"], existing["metadatas"], existing["embeddings"]
        )
    }


def rebuild_vectorstore(
    extractor_dir: Path,
    persist_dir: Path,
    entity_resolution_manifest_path: Path | None = None,
) -> VectorstoreResult:
    extractor_dir = Path(extractor_dir)
    persist_dir = Path(persist_dir)

    notes, skipped_files = load_concepts(extractor_dir)
    entity_map = _load_entity_map(entity_resolution_manifest_path)

    client = get_client(persist_dir)
    collection = get_collection(client)

    # diff against what's already indexed instead of wiping and re-embedding everything: an
    # embedding call is real model inference (Ollama nomic-embed-text), unlike graphdb's cheap
    # property writes, so re-paying it for every unchanged note on every run is real waste.
    existing = _existing_state(collection)
    new_ids = {n.concept_id for n in notes}
    stale_ids = [concept_id for concept_id in existing if concept_id not in new_ids]
    if stale_ids:
        collection.delete(ids=stale_ids)

    indexed_count = 0
    reembedded_count = 0
    failed_concept_ids: list[str] = []
    for note in notes:
        try:
            current_entity_id = entity_map.get(note.concept_id) or ""
            prior = existing.get(note.concept_id)
            content_unchanged = prior is not None and prior["content_hash"] == note.generated_content_hash

            if content_unchanged and prior["entity_id"] == current_entity_id:
                indexed_count += 1
                continue  # nothing changed at all since last run

            # content unchanged but entity_id enrichment moved (re-clustering): a cheap
            # metadata-only refresh reusing the existing embedding, no model call needed.
            vector = prior["embedding"] if content_unchanged else compute_embeddings([_embedding_text(note)])[0]
            collection.upsert(
                ids=[note.concept_id],
                embeddings=[vector],
                documents=[note.body],
                metadatas=[_metadata_for(note, current_entity_id)],
            )
            indexed_count += 1
            if not content_unchanged:
                reembedded_count += 1
        except Exception:
            failed_concept_ids.append(note.concept_id)

    return VectorstoreResult(
        generated_at=datetime.now(timezone.utc),
        note_count=len(notes),
        indexed_count=indexed_count,
        reembedded_count=reembedded_count,
        skipped_files=skipped_files,
        failed_concept_ids=failed_concept_ids,
        status="ok",
    )


def search(query: str, persist_dir: Path, n_results: int = 5) -> list[SearchResult]:
    persist_dir = Path(persist_dir)
    client = get_client(persist_dir)
    collection = get_collection(client)

    if collection.count() == 0:
        return []

    vector = compute_embeddings([query])[0]
    response = collection.query(query_embeddings=[vector], n_results=n_results)

    results: list[SearchResult] = []
    ids = response["ids"][0]
    documents = response["documents"][0]
    metadatas = response["metadatas"][0]
    distances = response["distances"][0]
    for concept_id, document, metadata, distance in zip(ids, documents, metadatas, distances):
        results.append(
            SearchResult(
                concept_id=concept_id,
                title=metadata["title"],
                tags=_decode_str_list(metadata["tags"]),
                source_doc_id=metadata["source_doc_id"],
                source_pages=_decode_int_list(metadata["source_pages"]),
                entity_id=metadata["entity_id"] or None,
                distance=distance,
                content=document,
            )
        )
    return results


def get_by_concept_ids(concept_ids: list[str], persist_dir: Path) -> list[SearchResult]:
    if not concept_ids:
        return []

    persist_dir = Path(persist_dir)
    client = get_client(persist_dir)
    collection = get_collection(client)

    response = collection.get(ids=concept_ids)

    results: list[SearchResult] = []
    for concept_id, document, metadata in zip(
        response["ids"], response["documents"], response["metadatas"]
    ):
        results.append(
            SearchResult(
                concept_id=concept_id,
                title=metadata["title"],
                tags=_decode_str_list(metadata["tags"]),
                source_doc_id=metadata["source_doc_id"],
                source_pages=_decode_int_list(metadata["source_pages"]),
                entity_id=metadata["entity_id"] or None,
                distance=None,
                content=document,
            )
        )
    return results
