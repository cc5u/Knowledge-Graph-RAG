from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from embeddings.chroma_store import DEFAULT_MODEL
from model_config import GENERATION_MODEL, JUDGE_MODEL
from storage.neo4j_store import Neo4jStore
from .runner import load_questions, run_evaluation, write_evaluation_outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare vector RAG with hybrid GraphRAG.")
    parser.add_argument("--questions", type=Path, default=Path("evaluation/questions.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/evaluation"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--question-id", action="append")
    parser.add_argument(
        "--per-category",
        type=int,
        help="Select up to this many questions from each category.",
    )
    parser.add_argument("--db-path", type=Path, default=Path("data/chroma"))
    parser.add_argument("--collection", default="course_materials")
    parser.add_argument("--embedding-model", default=DEFAULT_MODEL)
    parser.add_argument("--answer-model", default=GENERATION_MODEL)
    parser.add_argument("--judge-model", default=JUDGE_MODEL)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--ollama-host", default="http://localhost:11434")
    parser.add_argument("--vector-results", type=int, default=5)
    parser.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--neo4j-username", default=os.getenv("NEO4J_USERNAME", "neo4j"))
    parser.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", "ece1508-local-pass"))
    parser.add_argument("--neo4j-database", default=os.getenv("NEO4J_DATABASE", "neo4j"))
    args = parser.parse_args()

    questions = load_questions(args.questions)
    if args.question_id:
        requested = set(args.question_id)
        questions = [question for question in questions if question["id"] in requested]
    if args.per_category is not None:
        if args.per_category < 1:
            raise SystemExit("--per-category must be positive")
        counts = {}
        selected = []
        for question in questions:
            category = question["category"]
            if counts.get(category, 0) < args.per_category:
                selected.append(question)
                counts[category] = counts.get(category, 0) + 1
        questions = selected
    if args.limit is not None:
        questions = questions[: args.limit]
    with Neo4jStore(
        args.neo4j_uri,
        args.neo4j_username,
        args.neo4j_password,
        args.neo4j_database,
    ) as store:
        rows, report = run_evaluation(
            questions,
            store,
            args.db_path,
            args.collection,
            args.embedding_model,
            args.answer_model,
            args.ollama_host,
            args.vector_results,
            not args.no_judge,
            args.judge_model,
        )
    json_path, csv_path = write_evaluation_outputs(rows, report, args.output_dir)
    print(json.dumps(report["summary"], indent=2))
    print(f"JSON report: {json_path}")
    print(f"CSV metrics: {csv_path}")


if __name__ == "__main__":
    main()
