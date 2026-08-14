from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from .nomic import (
    DEFAULT_MODEL,
    EmbeddingSpec,
    embed_documents,
    embed_queries,
    input_hash,
    resolve_embedding_spec,
)


SPEC_METADATA_KEY = "embedding_spec"
SPEC_HASH_METADATA_KEY = "embedding_spec_hash"


def _batched(values: list[Any], batch_size: int) -> Iterable[list[Any]]:
    for start in range(0, len(values), batch_size):
        yield values[start : start + batch_size]


def load_chunks(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload.get("chunks"), list):
        raise ValueError(f"Expected a chunk artifact with a 'chunks' list: {path}")
    return payload


def _metadata(
    chunk: dict[str, Any], spec: EmbeddingSpec, embedding_input: str
) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "document_id": chunk["document_id"],
        "source_file": chunk["source_file"],
        "sequence": int(chunk["sequence"]),
        "pages": json.dumps(chunk.get("pages", [])),
        "section_path": json.dumps(chunk.get("section_path", []), ensure_ascii=False),
        "token_count": int(chunk.get("token_count", 0)),
        "embedding_model": spec.model,
        SPEC_HASH_METADATA_KEY: spec.fingerprint,
        "embedding_input_hash": input_hash(embedding_input),
    }
    if chunk.get("parent_note_id"):
        metadata["parent_note_id"] = chunk["parent_note_id"]
    return metadata


def _collection_metadata(spec: EmbeddingSpec) -> dict[str, str]:
    return {
        "hnsw:space": spec.distance,
        SPEC_METADATA_KEY: spec.canonical_json(),
        SPEC_HASH_METADATA_KEY: spec.fingerprint,
    }


def get_collection(
    database_path: Path,
    collection_name: str,
    spec: EmbeddingSpec | None = None,
):
    import chromadb

    client = chromadb.PersistentClient(path=str(database_path))
    expected = spec or EmbeddingSpec()
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata=_collection_metadata(expected),
        embedding_function=None,
    )
    metadata = collection.metadata or {}
    actual_hash = metadata.get(SPEC_HASH_METADATA_KEY)
    if collection.count() and actual_hash != expected.fingerprint:
        raise ValueError(
            f"Chroma collection {collection_name!r} has an incompatible or legacy "
            "embedding specification. Use a new collection name or rebuild it. "
            f"expected={expected.fingerprint}, actual={actual_hash!r}"
        )
    return collection


def delete_document_chunks(
    collection: Any,
    document_ids: Iterable[str],
) -> int:
    """Delete all indexed chunks belonging to the selected documents."""

    deleted = 0
    for document_id in sorted(set(document_ids)):
        result = collection.get(
            where={"document_id": document_id},
            include=[],
        )
        chunk_ids = result.get("ids") or []
        if not chunk_ids:
            continue
        collection.delete(ids=chunk_ids)
        deleted += len(chunk_ids)
    return deleted


def index_chunks(
    chunks_path: Path,
    database_path: Path,
    collection_name: str,
    model_name: str = DEFAULT_MODEL,
    batch_size: int = 32,
    replace_documents: bool = False,
    embed_fn=None,
) -> dict[str, int | str]:
    """Encode chunks and idempotently upsert them into persistent ChromaDB."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    artifact = load_chunks(chunks_path)
    chunks = artifact["chunks"]
    spec = resolve_embedding_spec(model_name)
    collection = get_collection(database_path, collection_name, spec)
    document_ids = {
        chunk["document_id"]
        for chunk in chunks
    }
    if artifact.get("document_id"):
        document_ids.add(artifact["document_id"])
    deleted = (
        delete_document_chunks(collection, document_ids)
        if replace_documents
        else 0
    )

    for batch in _batched(chunks, batch_size):
        documents = [chunk["text"] for chunk in batch]
        vectors, embedding_inputs = embed_documents(documents, spec, embed_fn)
        collection.upsert(
            ids=[chunk["id"] for chunk in batch],
            documents=documents,
            embeddings=vectors,
            metadatas=[
                _metadata(chunk, spec, embedding_input)
                for chunk, embedding_input in zip(batch, embedding_inputs)
            ],
        )

    return {
        "indexed": len(chunks),
        "collection_count": collection.count(),
        "collection": collection_name,
        "model": model_name,
        "embedding_spec_hash": spec.fingerprint,
        "replaced_documents": len(document_ids) if replace_documents else 0,
        "deleted": deleted,
    }


def query_collection(
    database_path: Path,
    collection_name: str,
    query: str,
    model_name: str = DEFAULT_MODEL,
    result_count: int = 5,
    embed_fn=None,
) -> dict[str, Any]:
    if result_count < 1:
        raise ValueError("result_count must be positive")

    spec = resolve_embedding_spec(model_name)
    collection = get_collection(database_path, collection_name, spec)
    if collection.count() == 0:
        return {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }
    query_vector = embed_queries([query], spec, embed_fn)[0]
    return collection.query(
        query_embeddings=[query_vector],
        n_results=min(result_count, collection.count()),
        include=["documents", "metadatas", "distances"],
    )
