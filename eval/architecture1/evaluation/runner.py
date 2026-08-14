from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path
from typing import Any

from generation.grounded import answer_question
from model_config import JUDGE_MODEL
from storage.neo4j_store import Neo4jStore
from .judge import judge_answer
from .metrics import (
    answer_token_f1,
    citation_validity,
    required_term_recall,
    retrieval_recall,
    source_id_recall,
)


def load_questions(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _mean(rows: list[dict[str, Any]], key: str) -> float:
    return statistics.fmean(float(row[key]) for row in rows) if rows else 0.0


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summaries = {}
    for mode in ("vector", "hybrid"):
        selected = [row for row in rows if row["mode"] == mode]
        summaries[mode] = {
            "questions": len(selected),
            "accuracy": round(_mean(selected, "accuracy"), 6),
            "faithfulness": round(_mean(selected, "faithfulness"), 6),
            "retrieval_recall": round(_mean(selected, "retrieval_recall"), 6),
            "vector_recall": round(_mean(selected, "vector_recall"), 6),
            "term_recall": round(_mean(selected, "term_recall"), 6),
            "answer_token_f1": round(_mean(selected, "answer_token_f1"), 6),
            "citation_validity": round(_mean(selected, "citation_validity"), 6),
            "latency_seconds": round(_mean(selected, "total_seconds"), 6),
            "context_characters": round(_mean(selected, "context_characters"), 2),
            "context_tokens": round(_mean(selected, "context_tokens"), 2),
        }

    summaries["hybrid_minus_vector"] = {
        key: round(summaries["hybrid"][key] - summaries["vector"][key], 6)
        for key in (
            "accuracy",
            "faithfulness",
            "retrieval_recall",
            "vector_recall",
            "term_recall",
            "answer_token_f1",
            "citation_validity",
            "latency_seconds",
            "context_characters",
            "context_tokens",
        )
    }
    return summaries


def run_evaluation(
    questions: list[dict[str, Any]],
    neo4j_store: Neo4jStore,
    database_path: Path,
    collection_name: str,
    embedding_model: str,
    answer_model: str,
    ollama_host: str,
    vector_results: int = 5,
    judge: bool = True,
    judge_model: str = JUDGE_MODEL,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    details = []
    for question in questions:
        for mode in ("vector", "hybrid"):
            hops = 2 if question["category"] == "multi_hop_graph" else 1
            result = answer_question(
                question["question"],
                mode,
                neo4j_store if mode == "hybrid" else None,
                database_path,
                collection_name,
                embedding_model,
                answer_model,
                ollama_host,
                vector_results,
                hops,
            )
            term_recall = required_term_recall(
                result["answer"],
                question.get("required_terms", []),
            )
            deterministic_faithfulness = citation_validity(result["citations"])
            judgment = (
                judge_answer(question, result, judge_model, ollama_host)
                if judge
                else {
                    "accuracy": term_recall,
                    "faithfulness": deterministic_faithfulness,
                    "rationale": "Deterministic proxy metrics used.",
                }
            )
            vector_recall = retrieval_recall(
                result["retrieval"]["vector_hits"],
                question.get("gold_chunk_ids", []),
            )
            retrieved_source_ids = {
                hit["chunk_id"]
                for hit in result["retrieval"]["vector_hits"]
            }
            if mode == "hybrid":
                retrieved_source_ids.update(
                    relationship.get("evidence_chunk_id")
                    for relationship in result["context"]["relationships"]
                    if relationship.get("evidence_chunk_id")
                )
            row = {
                "question_id": question["id"],
                "category": question["category"],
                "mode": mode,
                "accuracy": judgment["accuracy"],
                "faithfulness": judgment["faithfulness"],
                "retrieval_recall": source_id_recall(
                    retrieved_source_ids,
                    question.get("gold_chunk_ids", []),
                ),
                "vector_recall": vector_recall,
                "term_recall": term_recall,
                "answer_token_f1": answer_token_f1(
                    result["answer"],
                    question["reference_answer"],
                ),
                "citation_validity": deterministic_faithfulness,
                "retrieval_seconds": result["retrieval_seconds"],
                "generation_seconds": result["generation_seconds"],
                "total_seconds": result["total_seconds"],
                "context_characters": result["context"]["character_count"],
                "context_tokens": result["context"]["approximate_tokens"],
                "insufficient_evidence": result["insufficient_evidence"],
            }
            rows.append(row)
            details.append(
                {
                    "question": question,
                    "metrics": row,
                    "judge": judgment,
                    "result": result,
                }
            )
            print(
                f"{question['id']} {mode}: accuracy={row['accuracy']:.2f}, "
                f"faithfulness={row['faithfulness']:.2f}, "
                f"recall={row['retrieval_recall']:.2f}"
            )
    return rows, {"summary": summarize(rows), "details": details}


def write_evaluation_outputs(
    rows: list[dict[str, Any]],
    report: dict[str, Any],
    output_directory: Path,
) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    json_path = output_directory / "evaluation_report.json"
    csv_path = output_directory / "evaluation_metrics.csv"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with csv_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)
    return json_path, csv_path
