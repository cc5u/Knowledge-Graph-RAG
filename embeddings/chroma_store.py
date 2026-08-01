from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


def _batched(values: list[Any], batch_size: int) -> Iterable[list[Any]]:
    for start in range(0, len(values), batch_size):
        yield values[start : start + batch_size]


def load_chunks(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload.get("chunks"), list):
        raise ValueError(f"Expected a chunk artifact with a 'chunks' list: {path}")
    return payload


def _metadata(chunk: dict[str, Any]) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "document_id": chunk["document_id"],
        "source_file": chunk["source_file"],
        "sequence": int(chunk["sequence"]),
        "pages": json.dumps(chunk.get("pages", [])),
        "section_path": json.dumps(chunk.get("section_path", []), ensure_ascii=False),
        "token_count": int(chunk.get("token_count", 0)),
    }
    if chunk.get("parent_note_id"):
        metadata["parent_note_id"] = chunk["parent_note_id"]
    return metadata


def create_embedding_model(model_name: str = DEFAULT_MODEL):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def get_collection(database_path: Path, collection_name: str):
    import chromadb

    client = chromadb.PersistentClient(path=str(database_path))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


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
) -> dict[str, int | str]:
    """Encode chunks and idempotently upsert them into persistent ChromaDB."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    artifact = load_chunks(chunks_path)
    chunks = artifact["chunks"]
    model = create_embedding_model(model_name)
    collection = get_collection(database_path, collection_name)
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
        vectors = model.encode(
            documents,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        collection.upsert(
            ids=[chunk["id"] for chunk in batch],
            documents=documents,
            embeddings=vectors.tolist(),
            metadatas=[_metadata(chunk) for chunk in batch],
        )

    return {
        "indexed": len(chunks),
        "collection_count": collection.count(),
        "collection": collection_name,
        "model": model_name,
        "replaced_documents": len(document_ids) if replace_documents else 0,
        "deleted": deleted,
    }


def query_collection(
    database_path: Path,
    collection_name: str,
    query: str,
    model_name: str = DEFAULT_MODEL,
    result_count: int = 5,
) -> dict[str, Any]:
    if result_count < 1:
        raise ValueError("result_count must be positive")

    model = create_embedding_model(model_name)
    collection = get_collection(database_path, collection_name)
    if collection.count() == 0:
        return {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }
    query_vector = model.encode(
        [f"{QUERY_INSTRUCTION}{query}"],
        normalize_embeddings=True,
        show_progress_bar=False,
    )[0]
    return collection.query(
        query_embeddings=[query_vector.tolist()],
        n_results=min(result_count, collection.count()),
        include=["documents", "metadatas", "distances"],
    )
