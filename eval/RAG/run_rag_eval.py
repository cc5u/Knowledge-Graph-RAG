"""Runs every question in eval/RAG/question.csv through the real RAG pipeline
(rag.pipeline.answer_question) and writes the raw results to eval/RAG/rag_eval_raw.json.

Runs inside the backend container — answer_question needs Chroma (vectorstore) and Neo4j
(graph expansion), which live in the `output` Docker named volume (see backend/compose.yaml),
not a host bind mount. Same execution model as eval/scalability/check_scalability.py:
    docker exec ece1508-rag-worker-1 python eval/RAG/run_rag_eval.py

Then copy the result out to the host:
    docker cp ece1508-rag-worker-1:/app/eval/RAG/rag_eval_raw.json eval/RAG/rag_eval_raw.json

eval/RAG/score_rag_eval.py (host-side) scores the result against question.csv's gold columns.
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from rag.pipeline import answer_question  # noqa: E402

QUESTIONS_CSV = ROOT / "eval" / "RAG" / "question.csv"
OUTPUT_JSON = ROOT / "eval" / "RAG" / "rag_eval_raw.json"

N_RESULTS = 5


def _citation_dict(c) -> dict:
    return {
        "concept_id": c.concept_id,
        "source_doc_id": c.source_doc_id,
        "source_pages": c.source_pages,
        "distance": c.distance,
        "via_graph": c.via_graph,
    }


def _context_dict(c) -> dict:
    return {
        "concept_id": c.concept_id,
        "title": c.title,
        "content": c.content,
        "source_doc_id": c.source_doc_id,
        "rank": c.rank,
        "via_graph": c.via_graph,
    }


def _retrieved_contexts(result) -> list[dict]:
    """Vector + graph contexts in rank order — the actual text handed to the generation
    model, needed for LLM-judge metrics (faithfulness, context precision) that score_rag_eval.py
    computes. Empty if include_trace wasn't honored (shouldn't happen, but don't crash)."""
    if not result.trace:
        return []
    combined = result.trace.vector_contexts + result.trace.graph_contexts
    return [_context_dict(c) for c in sorted(combined, key=lambda c: c.rank)]


def main() -> None:
    with QUESTIONS_CSV.open(newline="", encoding="utf-8") as f:
        questions = list(csv.DictReader(f))
    if not questions:
        raise SystemExit(f"no questions found in {QUESTIONS_CSV}")

    settings = get_settings()
    results = []
    for i, row in enumerate(questions, start=1):
        result = answer_question(
            row["Question"], settings.vectorstore_dir, n_results=N_RESULTS,
            use_graph=True, include_trace=True,
        )
        results.append({
            "number": row["#"],
            "question": row["Question"],
            "gold_answer": row["Gold Answer"],
            "gold_source_doc_id": row["Source Doc ID"],
            "gold_source_pages": row["Source Page(s)"],
            "answer": result.answer,
            "status": result.status,
            "error": result.error,
            "citations": [_citation_dict(c) for c in result.citations],
            "used_source_ids": result.used_source_ids,
            "retrieved_contexts": _retrieved_contexts(result),
            "timing": result.trace.timing.model_dump() if result.trace else None,
        })
        print(f"question {i:2d}/{len(questions)}: status={result.status} "
              f"citations={len(result.citations)} used_sources={len(result.used_source_ids)}")

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\ndone — wrote {len(results)} results to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
