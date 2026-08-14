from __future__ import annotations

import re
from typing import Any


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "is", "it", "of", "on", "or", "the", "to", "what",
    "when", "where", "which", "who", "why", "with",
}

DEFAULT_WEIGHTS = {
    "vector_rank": 0.25,
    "graph_distance": 0.20,
    "evidence_quality": 0.15,
    "query_relevance": 0.40,
}


def _terms(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.casefold())
        if token not in STOP_WORDS and len(token) > 1
    }


def query_relevance(query: str, relationship: dict[str, Any]) -> float:
    query_terms = _terms(query)
    if not query_terms:
        return 0.0
    relationship_text = " ".join(
        str(relationship.get(field, ""))
        for field in ("source", "relation", "target", "evidence", "section_path")
    )
    return len(query_terms.intersection(_terms(relationship_text))) / len(query_terms)


def evidence_quality(relationship: dict[str, Any]) -> float:
    evidence = str(relationship.get("evidence", "")).strip()
    length_score = min(len(evidence) / 80.0, 1.0)
    return min(
        1.0,
        0.4 * length_score
        + 0.25 * bool(relationship.get("pages"))
        + 0.20 * bool(relationship.get("source_file"))
        + 0.15 * bool(relationship.get("evidence_chunk_id")),
    )


def rerank_relationships(
    query: str,
    relationships: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    weights = weights or DEFAULT_WEIGHTS
    if abs(sum(weights.values()) - 1.0) > 1e-6:
        raise ValueError("Reranking weights must sum to 1.0")

    ranked = []
    for relationship in relationships:
        evidence_rank = relationship.get("evidence_rank")
        anchor_rank = int(relationship.get("anchor_rank") or 1)
        effective_rank = int(evidence_rank or anchor_rank)
        distance = max(1, int(relationship.get("graph_distance") or 1))
        components = {
            "vector_rank": 1.0 / effective_rank,
            "graph_distance": 1.0 / distance,
            "evidence_quality": evidence_quality(relationship),
            "query_relevance": query_relevance(query, relationship),
        }
        score = sum(weights[name] * value for name, value in components.items())
        ranked.append(
            {
                **relationship,
                "rerank_score": round(score, 6),
                "score_components": {
                    name: round(value, 6)
                    for name, value in components.items()
                },
            }
        )

    return sorted(
        ranked,
        key=lambda item: (
            -item["rerank_score"],
            int(item.get("graph_distance") or 1),
            int(item.get("anchor_rank") or 1),
            item.get("source", ""),
        ),
    )
