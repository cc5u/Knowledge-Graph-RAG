"""Collect paired Architecture 2 vector and hybrid RAG traces.

This evaluator deliberately composes the current application's public pipeline
components instead of changing ``rag.pipeline`` to expose experiment-only trace
fields. Generated records are written under ``output/`` and remain untracked.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path
from time import perf_counter
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@cache
def _pipeline_components() -> tuple[Any, ...]:
    try:
        from rag.client import call_generation
        from rag.graph_context import expand_with_graph
        from rag.parsing import AnswerParseError, parse_answer
        from rag.prompts import render_grounding_prompt
        from vectorstore.pipeline import search
    except ImportError as error:
        raise SystemExit(
            "Architecture 2 runtime dependencies are missing; install "
            "backend/requirements.txt"
        ) from error
    return (
        call_generation,
        expand_with_graph,
        AnswerParseError,
        parse_answer,
        render_grounding_prompt,
        search,
    )


def load_questions(path: Path) -> list[dict[str, Any]]:
    questions = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        question = json.loads(line)
        required = {"id", "category", "question", "reference_answer"}
        missing = required - question.keys()
        if missing:
            raise ValueError(f"{path}:{line_number}: missing fields {sorted(missing)}")
        question.setdefault("reference_concept_ids", [])
        question.setdefault("reference_pages", [])
        question.setdefault("answerable", True)
        question.setdefault("grading_notes", [])
        questions.append(question)
    return questions


def id_precision_recall(
    retrieved_ids: list[str], reference_ids: list[str]
) -> tuple[float | None, float | None]:
    if not reference_ids:
        return None, None
    retrieved = set(retrieved_ids)
    reference = set(reference_ids)
    precision = len(retrieved & reference) / len(retrieved) if retrieved else 0.0
    recall = len(retrieved & reference) / len(reference)
    return precision, recall


def _context_payload(result: Any, *, via_graph: bool) -> dict[str, Any]:
    return {
        "concept_id": result.concept_id,
        "title": result.title,
        "content": result.content,
        "source_doc_id": result.source_doc_id,
        "source_pages": result.source_pages,
        "entity_id": result.entity_id,
        "distance": result.distance,
        "via_graph": via_graph,
    }


def run_variant(
    question: dict[str, Any],
    variant: str,
    persist_dir: Path,
    n_results: int,
    max_graph_results: int,
) -> dict[str, Any]:
    started = perf_counter()
    retrieval_seconds = 0.0
    graph_seconds = 0.0
    generation_seconds = 0.0
    (
        call_generation,
        expand_with_graph,
        AnswerParseError,
        parse_answer,
        render_grounding_prompt,
        search,
    ) = _pipeline_components()
    vector_results: list[Any] = []
    graph_results: list[Any] = []
    response = ""
    status = "ok"
    error: str | None = None
    expansion_note: str | None = None

    try:
        stage_started = perf_counter()
        vector_results = search(question["question"], persist_dir, n_results)
        retrieval_seconds = perf_counter() - stage_started

        combined = vector_results
        graph_ids: set[str] = set()
        if variant == "hybrid":
            stage_started = perf_counter()
            combined, graph_ids, expansion_note = expand_with_graph(
                vector_results, persist_dir, max_extra=max_graph_results
            )
            graph_seconds = perf_counter() - stage_started
            graph_results = [
                result for result in combined if result.concept_id in graph_ids
            ]

        if combined:
            stage_started = perf_counter()
            raw = call_generation(
                render_grounding_prompt(
                    question["question"], combined, frozenset(graph_ids)
                )
            )
            generation_seconds = perf_counter() - stage_started
            response = parse_answer(raw).answer
        else:
            response = "I don't know — no relevant notes were found for this question."
    except AnswerParseError as exc:
        status = "error"
        error = f"answer parsing failed: {exc}"
    except Exception as exc:  # keep the experiment resumable after one failed pair
        status = "error"
        error = str(exc)

    contexts = [
        *(_context_payload(result, via_graph=False) for result in vector_results),
        *(_context_payload(result, via_graph=True) for result in graph_results),
    ]
    retrieved_ids = [context["concept_id"] for context in contexts]
    precision, recall = id_precision_recall(
        retrieved_ids, question["reference_concept_ids"]
    )
    return {
        "question_id": question["id"],
        "category": question["category"],
        "variant": variant,
        "user_input": question["question"],
        "response": response,
        "reference": question["reference_answer"],
        "answerable": question["answerable"],
        "grading_notes": question["grading_notes"],
        "retrieved_contexts": [context["content"] for context in contexts],
        "retrieved_context_records": contexts,
        "retrieved_context_ids": retrieved_ids,
        "reference_context_ids": question["reference_concept_ids"],
        "reference_pages": question["reference_pages"],
        "vector_context_ids": [result.concept_id for result in vector_results],
        "graph_context_ids": [result.concept_id for result in graph_results],
        "id_context_precision": precision,
        "id_context_recall": recall,
        "status": status,
        "error": error,
        "graph_expansion_note": expansion_note,
        "retrieval_seconds": retrieval_seconds,
        "graph_seconds": graph_seconds,
        "generation_seconds": generation_seconds,
        "total_seconds": perf_counter() - started,
    }


def _completed_keys(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            keys.add((record["question_id"], record["variant"]))
    return keys


def _write_summary(records_path: Path, summary_path: Path) -> None:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in records_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            groups[record["variant"]].append(record)

    summary = {}
    for variant, records in sorted(groups.items()):
        summary[variant] = {
            "questions": len(records),
            "successful": sum(record["status"] == "ok" for record in records),
        }
        for field in (
            "id_context_precision",
            "id_context_recall",
            "retrieval_seconds",
            "graph_seconds",
            "generation_seconds",
            "total_seconds",
        ):
            values = [
                float(record[field])
                for record in records
                if record.get(field) is not None
            ]
            summary[variant][field] = statistics.fmean(values) if values else None
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--questions", type=Path, default=ROOT / "eval/ragas/questions.jsonl"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "output/evaluation/ragas/architecture2/raw_results.jsonl",
    )
    parser.add_argument(
        "--persist-dir", type=Path, default=ROOT / "output/vectorstore/chroma"
    )
    parser.add_argument(
        "--variants",
        nargs="+",
        choices=("vector", "hybrid"),
        default=("vector", "hybrid"),
    )
    parser.add_argument("--n-results", type=int, default=5)
    parser.add_argument("--max-graph-results", type=int, default=5)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()

    if args.n_results < 1:
        raise SystemExit("--n-results must be positive")
    if args.max_graph_results < 0:
        raise SystemExit("--max-graph-results cannot be negative")

    questions = load_questions(args.questions)
    if args.limit is not None:
        questions = questions[: args.limit]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.no_resume:
        args.output.write_text("", encoding="utf-8")
    completed = _completed_keys(args.output)

    with args.output.open("a", encoding="utf-8") as output:
        for question in questions:
            for variant in args.variants:
                key = (question["id"], variant)
                if key in completed:
                    continue
                record = run_variant(
                    question,
                    variant,
                    args.persist_dir,
                    args.n_results,
                    args.max_graph_results,
                )
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
                output.flush()
                print(
                    f"{question['id']} {variant}: status={record['status']} "
                    f"retrieved={len(record['retrieved_context_ids'])}"
                )

    summary_path = args.output.with_name("experiment_summary.json")
    _write_summary(args.output, summary_path)
    print(f"Raw results: {args.output}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
