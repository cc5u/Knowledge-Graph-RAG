from __future__ import annotations

import argparse
import json
import statistics
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any


def load_questions(path: Path) -> list[dict[str, Any]]:
    questions = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        text = row.get("question") or row.get("user_input")
        reference = row.get("reference_answer") or row.get("reference")
        if not text or reference is None:
            raise ValueError(
                f"{path}:{line_number}: question/user_input and reference are required"
            )
        questions.append(
            {
                **row,
                "id": row.get("id") or row.get("question_id") or f"q{line_number:03d}",
                "question": text,
                "reference_answer": reference,
            }
        )
    return questions


def call_backend(
    base_url: str,
    question: str,
    use_graph: bool,
    n_results: int,
    max_graph_results: int,
) -> dict[str, Any]:
    body = json.dumps(
        {
            "question": question,
            "n_results": n_results,
            "use_graph": use_graph,
            "include_trace": True,
            "max_relationships": max_graph_results,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/v1/questions",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Backend returned HTTP {error.code}: {detail}") from error


def record(question: dict[str, Any], variant: str, answer: dict[str, Any]) -> dict[str, Any]:
    trace = answer.get("trace") or {}
    vector = trace.get("vector_contexts", [])
    graph = trace.get("graph_contexts", [])
    contexts = [*vector, *graph]
    timing = trace.get("timing", {})
    return {
        "question_id": question["id"],
        "category": question.get("category", "unspecified"),
        "variant": variant,
        "user_input": question["question"],
        "response": answer.get("answer", ""),
        "reference": question["reference_answer"],
        "answerable": question.get("answerable", True),
        "grading_notes": question.get("grading_notes", []),
        "reference_context_ids": question.get("reference_concept_ids", []),
        "reference_pages": question.get("reference_pages", []),
        "retrieved_contexts": [item.get("content", "") for item in contexts],
        "retrieved_context_ids": [item.get("source_id") for item in contexts],
        "retrieved_context_metadata": [
            {
                "source_id": item.get("source_id"),
                "source_file": item.get("source_file"),
                "pages": item.get("pages", []),
                "via_graph": item.get("via_graph", False),
            }
            for item in contexts
        ],
        "vector_context_ids": [item.get("source_id") for item in vector],
        "graph_context_ids": [item.get("source_id") for item in graph],
        "used_source_ids": answer.get("used_source_ids", []),
        "status": answer.get("status", "error"),
        "error": answer.get("error"),
        **timing,
    }


def completed(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    return {
        (row["question_id"], row["variant"])
        for row in (
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }


def write_summary(raw_path: Path) -> Path:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in raw_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            groups[row["variant"]].append(row)
    summary = {}
    for variant, rows in sorted(groups.items()):
        summary[variant] = {
            "questions": len(rows),
            "successful": sum(row["status"] == "ok" for row in rows),
        }
        for key in ("retrieval_seconds", "generation_seconds", "total_seconds"):
            values = [float(row[key]) for row in rows if row.get(key) is not None]
            summary[variant][key] = statistics.fmean(values) if values else None
    path = raw_path.with_name("experiment_summary.json")
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Collect paired Architecture 1 backend traces for Ragas."
    )
    parser.add_argument("--questions", type=Path, default=Path("evaluation/questions.jsonl"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/architecture1/backend/evaluation/raw_results.jsonl"),
    )
    parser.add_argument("--base-url", default="http://localhost:8001")
    parser.add_argument(
        "--variants", nargs="+", choices=("vector", "hybrid"), default=("vector", "hybrid")
    )
    parser.add_argument("--n-results", type=int, default=5)
    parser.add_argument(
        "--max-graph-results",
        type=int,
        default=5,
        help="Maximum graph facts added to hybrid context; matches Architecture 2.",
    )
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
    done = completed(args.output)
    with args.output.open("a", encoding="utf-8") as output:
        for question in questions:
            for variant in args.variants:
                key = (question["id"], variant)
                if key in done:
                    continue
                answer = call_backend(
                    args.base_url,
                    question["question"],
                    variant == "hybrid",
                    args.n_results,
                    args.max_graph_results,
                )
                row = record(question, variant, answer)
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
                output.flush()
                print(
                    f"{question['id']} {variant}: status={row['status']} "
                    f"contexts={len(row['retrieved_contexts'])}"
                )
    summary = write_summary(args.output)
    print(f"Raw results: {args.output}")
    print(f"Summary: {summary}")


if __name__ == "__main__":
    main()
