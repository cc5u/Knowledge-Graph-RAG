from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from embeddings.chroma_store import DEFAULT_MODEL, query_collection
from storage.neo4j_store import Neo4jStore
from .rerank import DEFAULT_WEIGHTS, rerank_relationships


def _first_list(result: dict[str, Any], key: str) -> list[Any]:
    values = result.get(key) or [[]]
    return values[0] if values else []


def _decode_json_metadata(value: Any, fallback: list[Any]) -> list[Any]:
    if isinstance(value, list):
        return value
    if not isinstance(value, str):
        return fallback
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return fallback
    return decoded if isinstance(decoded, list) else fallback


def format_vector_hits(result: dict[str, Any]) -> list[dict[str, Any]]:
    ids = _first_list(result, "ids")
    documents = _first_list(result, "documents")
    metadatas = _first_list(result, "metadatas")
    distances = _first_list(result, "distances")
    hits: list[dict[str, Any]] = []

    for index, chunk_id in enumerate(ids):
        metadata = metadatas[index] or {}
        hits.append(
            {
                "rank": index + 1,
                "chunk_id": chunk_id,
                "distance": float(distances[index]),
                "text": documents[index],
                "document_id": metadata.get("document_id"),
                "parent_note_id": metadata.get("parent_note_id"),
                "source_file": metadata.get("source_file"),
                "pages": _decode_json_metadata(metadata.get("pages"), []),
                "section_path": _decode_json_metadata(
                    metadata.get("section_path"),
                    [],
                ),
            }
        )
    return hits


def hybrid_retrieve(
    query: str,
    neo4j_store: Neo4jStore,
    database_path: Path = Path("data/chroma"),
    collection_name: str = "course_materials",
    model_name: str = DEFAULT_MODEL,
    vector_results: int = 5,
    graph_hops: int = 1,
    relationship_limit: int = 100,
    rerank_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Retrieve semantic chunks, then expand their graph anchor entities."""

    raw_vector_result = query_collection(
        database_path,
        collection_name,
        query,
        model_name,
        vector_results,
    )
    vector_hits = format_vector_hits(raw_vector_result)
    chunk_ids = [hit["chunk_id"] for hit in vector_hits]
    graph = neo4j_store.fetch_neighborhood(
        chunk_ids,
        graph_hops,
        relationship_limit,
    )
    graph["relationships"] = rerank_relationships(
        query,
        graph["relationships"],
        rerank_weights,
    )
    return {
        "query": query,
        "settings": {
            "collection": collection_name,
            "embedding_model": model_name,
            "vector_results": vector_results,
            "graph_hops": graph_hops,
            "relationship_limit": relationship_limit,
            "rerank_weights": rerank_weights or DEFAULT_WEIGHTS,
        },
        "vector_hits": vector_hits,
        "graph": graph,
    }


def vector_retrieve(
    query: str,
    database_path: Path = Path("data/chroma"),
    collection_name: str = "course_materials",
    model_name: str = DEFAULT_MODEL,
    vector_results: int = 5,
) -> dict[str, Any]:
    raw_result = query_collection(
        database_path,
        collection_name,
        query,
        model_name,
        vector_results,
    )
    return {
        "query": query,
        "settings": {
            "collection": collection_name,
            "embedding_model": model_name,
            "vector_results": vector_results,
        },
        "vector_hits": format_vector_hits(raw_result),
        "graph": {"anchor_entities": [], "relationships": []},
    }
