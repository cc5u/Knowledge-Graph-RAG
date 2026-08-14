from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from embeddings.chroma_store import DEFAULT_MODEL
from retrieval.hybrid import vector_retrieve


def _normalized_source(value: str) -> str:
    name = Path(value).name
    prefix, separator, remainder = name.partition("-")
    return remainder if separator and prefix.isdigit() and len(prefix) == 3 else name


def load_gold_concepts(extractor_dir: Path) -> dict[str, dict[str, Any]]:
    concepts = {}
    for path in sorted(extractor_dir.glob("*.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        source_file = _normalized_source(manifest["source_filename"])
        for section in manifest.get("sections", []):
            for concept in section.get("concepts", []):
                concepts[concept["concept_id"]] = {
                    "source_file": source_file,
                    "pages": set(concept["source_pages"]),
                }
    return concepts


def load_questions_from_raw_results(path: Path) -> list[dict[str, Any]]:
    questions = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        questions.setdefault(
            record["question_id"],
            {
                "id": record["question_id"],
                "category": record["category"],
                "question": record["user_input"],
                "reference_concept_ids": record["reference_context_ids"],
            },
        )
    return list(questions.values())


def provenance_metrics(
    hits: list[dict[str, Any]], gold: list[dict[str, Any]]
) -> dict[str, float]:
    if not gold:
        return {"precision_at_5": 0.0, "recall_at_5": 0.0, "reciprocal_rank": 0.0}

    def relevant(hit: dict[str, Any], concept: dict[str, Any]) -> bool:
        return (
            _normalized_source(hit.get("source_file") or "")
            == concept["source_file"]
            and bool(set(hit.get("pages") or []) & concept["pages"])
        )

    relevant_hits = [any(relevant(hit, concept) for concept in gold) for hit in hits]
    covered = sum(any(relevant(hit, concept) for hit in hits) for concept in gold)
    first_rank = next(
        (rank for rank, is_relevant in enumerate(relevant_hits, 1) if is_relevant), None
    )
    return {
        "precision_at_5": sum(relevant_hits) / len(hits) if hits else 0.0,
        "recall_at_5": covered / len(gold),
        "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
    }


def run_benchmark(
    questions: list[dict[str, Any]],
    gold_concepts: dict[str, dict[str, Any]],
    database_path: Path,
    collection_name: str,
    model_name: str = DEFAULT_MODEL,
    result_count: int = 5,
) -> dict[str, Any]:
    details = []
    for question in questions:
        reference_ids = question["reference_concept_ids"]
        if not reference_ids:
            continue
        missing = [item for item in reference_ids if item not in gold_concepts]
        if missing:
            raise ValueError(f"Missing gold concepts for {question['id']}: {missing}")
        retrieval = vector_retrieve(
            question["question"],
            database_path,
            collection_name,
            model_name,
            result_count,
        )
        hits = retrieval["vector_hits"]
        metrics = provenance_metrics(
            hits, [gold_concepts[item] for item in reference_ids]
        )
        details.append(
            {
                "question_id": question["id"],
                "category": question["category"],
                **metrics,
                "retrieved": [
                    {
                        "chunk_id": hit["chunk_id"],
                        "source_file": hit["source_file"],
                        "pages": hit["pages"],
                        "distance": hit["distance"],
                    }
                    for hit in hits
                ],
            }
        )

    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for detail in details:
        by_category[detail["category"]].append(detail)

    def summarize(rows: list[dict[str, Any]]) -> dict[str, float | int]:
        return {
            "questions": len(rows),
            "precision_at_5": statistics.fmean(row["precision_at_5"] for row in rows),
            "recall_at_5": statistics.fmean(row["recall_at_5"] for row in rows),
            "mrr_at_5": statistics.fmean(row["reciprocal_rank"] for row in rows),
            "hit_rate_at_5": statistics.fmean(
                float(row["reciprocal_rank"] > 0) for row in rows
            ),
        }

    return {
        "metric_note": (
            "Cross-architecture relevance uses source-file and page overlap for each "
            "Architecture2 gold concept because Architecture1 has different chunk IDs."
        ),
        "summary": summarize(details),
        "by_category": {
            category: summarize(rows) for category, rows in sorted(by_category.items())
        },
        "details": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run retrieval-only evaluation for controlled Architecture1."
    )
    parser.add_argument(
        "--questions-from",
        type=Path,
        default=Path("output/evaluation/rerun/raw_results.jsonl"),
    )
    parser.add_argument("--extractor-dir", type=Path, default=Path("output/extractor"))
    parser.add_argument(
        "--db-path", type=Path, default=Path("output/architecture1/chroma")
    )
    parser.add_argument("--collection", default="architecture1_nomic_prefixed_v1")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--results", type=int, default=5)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/architecture1/retrieval_evaluation.json"),
    )
    args = parser.parse_args()

    report = run_benchmark(
        load_questions_from_raw_results(args.questions_from),
        load_gold_concepts(args.extractor_dir),
        args.db_path,
        args.collection,
        args.model,
        args.results,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary": report["summary"], "by_category": report["by_category"]}, indent=2))
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
