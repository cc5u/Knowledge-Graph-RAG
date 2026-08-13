from __future__ import annotations

from typing import Any

from backend.config import Settings
from backend.models import QuestionRequest
from generation.grounded import answer_question
from storage.neo4j_store import Neo4jStore


def _vector_context(hit: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_id": hit["chunk_id"],
        "content": hit.get("text", ""),
        "source_file": hit.get("source_file"),
        "pages": hit.get("pages", []),
        "rank": hit.get("rank"),
        "distance": hit.get("distance"),
        "via_graph": False,
    }


def _graph_context(relationship: dict[str, Any], rank: int) -> dict[str, Any]:
    statement = (
        f"{relationship.get('source')} --{relationship.get('relation')}--> "
        f"{relationship.get('target')}. Evidence: {relationship.get('evidence', '')}"
    )
    return {
        "source_id": relationship.get("evidence_chunk_id"),
        "content": statement,
        "source_file": relationship.get("source_file"),
        "pages": relationship.get("pages", []),
        "rank": rank,
        "distance": relationship.get("graph_distance"),
        "via_graph": True,
    }


def ask(request: QuestionRequest, settings: Settings) -> dict[str, Any]:
    mode = "hybrid" if request.use_graph else "vector"
    store = None
    try:
        if request.use_graph:
            if not settings.neo4j_password:
                raise ValueError("NEO4J_PASSWORD is required for hybrid queries")
            store = Neo4jStore(
                settings.neo4j_uri,
                settings.neo4j_username,
                settings.neo4j_password,
                settings.neo4j_database,
            )
            store.verify_connectivity()
        result = answer_question(
            request.question,
            mode,
            store,
            settings.vectorstore_dir,
            settings.collection_name,
            settings.embedding_model,
            settings.generation_model,
            settings.ollama_host,
            request.n_results,
            request.graph_hops,
            request.relationship_limit,
            request.n_results,
            request.max_relationships,
        )
    except Exception as error:
        return {
            "question": request.question,
            "answer": "",
            "citations": [],
            "used_source_ids": [],
            "status": "error",
            "error": str(error),
            "trace": None,
        }
    finally:
        if store is not None:
            store.close()

    retrieval = result["retrieval"]
    vector_contexts = [_vector_context(hit) for hit in retrieval["vector_hits"]]
    relationships = retrieval.get("graph", {}).get("relationships", [])
    graph_contexts = [
        _graph_context(item, len(vector_contexts) + rank)
        for rank, item in enumerate(relationships[: request.max_relationships], 1)
    ]
    citations = result.get("citations", [])
    used_source_ids = list(
        dict.fromkeys(
            citation["chunk_id"]
            for citation in citations
            if citation.get("valid") and citation.get("chunk_id")
        )
    )
    trace = None
    if request.include_trace:
        trace = {
            "use_graph": request.use_graph,
            "vector_contexts": vector_contexts,
            "graph_contexts": graph_contexts,
            "timing": {
                "retrieval_seconds": result.get("retrieval_seconds", 0.0),
                "generation_seconds": result.get("generation_seconds", 0.0),
                "total_seconds": result.get("total_seconds", 0.0),
            },
            "retrieval_settings": retrieval.get("settings", {}),
        }
    return {
        "question": request.question,
        "answer": result["answer"],
        "citations": citations,
        "used_source_ids": used_source_ids,
        "status": "ok",
        "error": None,
        "insufficient_evidence": result.get("insufficient_evidence", False),
        "trace": trace,
    }
