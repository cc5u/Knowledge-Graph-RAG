from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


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


def record_from_answer(
    question: dict[str, Any], variant: str, answer: Any
) -> dict[str, Any]:
    trace = answer.trace
    vector_contexts = trace.vector_contexts if trace else []
    graph_contexts = trace.graph_contexts if trace else []
    contexts = vector_contexts + graph_contexts
    retrieved_ids = [context.concept_id for context in contexts]
    precision, recall = id_precision_recall(
        retrieved_ids, question["reference_concept_ids"]
    )
    timing = trace.timing.model_dump() if trace else {}
    return {
        "question_id": question["id"],
        "category": question["category"],
        "variant": variant,
        "user_input": question["question"],
        "response": answer.answer,
        "reference": question["reference_answer"],
        "answerable": question["answerable"],
        "grading_notes": question["grading_notes"],
        "retrieved_contexts": [context.content for context in contexts],
        "retrieved_context_ids": retrieved_ids,
        "reference_context_ids": question["reference_concept_ids"],
        "vector_context_ids": [context.concept_id for context in vector_contexts],
        "graph_context_ids": [context.concept_id for context in graph_contexts],
        "used_source_ids": answer.used_source_ids,
        "id_context_precision": precision,
        "id_context_recall": recall,
        "status": answer.status,
        "error": answer.error,
        "graph_expansion_note": answer.graph_expansion_note,
        **timing,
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
    from rag.pipeline import answer_question

    parser = argparse.ArgumentParser(
        description="Run paired vector and graph RAG experiments with evaluation traces."
    )
    parser.add_argument(
        "--questions", type=Path, default=Path("evaluation/questions.jsonl")
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/architecture2/backend/evaluation/raw_results.jsonl"),
    )
    parser.add_argument(
        "--persist-dir", type=Path, default=Path("output/vectorstore/chroma")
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
                answer = answer_question(
                    question["question"],
                    args.persist_dir,
                    n_results=args.n_results,
                    use_graph=variant == "hybrid",
                    include_trace=True,
                    max_graph_results=args.max_graph_results,
                )
                record = record_from_answer(question, variant, answer)
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
                output.flush()
                print(
                    f"{question['id']} {variant}: status={answer.status} "
                    f"retrieved={len(record['retrieved_context_ids'])}"
                )

    summary_path = args.output.with_name("experiment_summary.json")
    _write_summary(args.output, summary_path)
    print(f"Raw results: {args.output}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
