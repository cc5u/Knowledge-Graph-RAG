from __future__ import annotations

import re
from collections import Counter
from typing import Any


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def answer_token_f1(answer: str, reference: str) -> float:
    answer_tokens = _tokens(answer)
    reference_tokens = _tokens(reference)
    if not answer_tokens or not reference_tokens:
        return 0.0
    overlap = sum((Counter(answer_tokens) & Counter(reference_tokens)).values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(answer_tokens)
    recall = overlap / len(reference_tokens)
    return 2 * precision * recall / (precision + recall)


def required_term_recall(answer: str, required_terms: list[str]) -> float:
    if not required_terms:
        return 1.0
    normalized_answer = " ".join(_tokens(answer))
    found = sum(
        " ".join(_tokens(term)) in normalized_answer
        for term in required_terms
    )
    return found / len(required_terms)


def retrieval_recall(
    vector_hits: list[dict[str, Any]],
    gold_chunk_ids: list[str],
) -> float:
    if not gold_chunk_ids:
        return 1.0
    retrieved = {hit["chunk_id"] for hit in vector_hits}
    return len(retrieved.intersection(gold_chunk_ids)) / len(gold_chunk_ids)


def source_id_recall(
    retrieved_chunk_ids: set[str],
    gold_chunk_ids: list[str],
) -> float:
    if not gold_chunk_ids:
        return 1.0
    return len(retrieved_chunk_ids.intersection(gold_chunk_ids)) / len(gold_chunk_ids)


def citation_validity(citations: list[dict[str, Any]]) -> float:
    if not citations:
        return 0.0
    return sum(bool(citation.get("valid")) for citation in citations) / len(citations)
