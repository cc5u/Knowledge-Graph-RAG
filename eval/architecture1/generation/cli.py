from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from embeddings.chroma_store import DEFAULT_MODEL
from model_config import GENERATION_MODEL
from storage.neo4j_store import Neo4jStore
from .grounded import answer_question


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a grounded answer from vector or hybrid retrieval.")
    parser.add_argument("question")
    parser.add_argument("--mode", choices=("vector", "hybrid"), default="hybrid")
    parser.add_argument("--db-path", type=Path, default=Path("data/chroma"))
    parser.add_argument("--collection", default="course_materials")
    parser.add_argument("--embedding-model", default=DEFAULT_MODEL)
    parser.add_argument("--answer-model", default=GENERATION_MODEL)
    parser.add_argument("--ollama-host", default="http://localhost:11434")
    parser.add_argument("--vector-results", type=int, default=5)
    parser.add_argument("--graph-hops", type=int, choices=(1, 2), default=1)
    parser.add_argument("--relationship-limit", type=int, default=50)
    parser.add_argument("--max-chunks", type=int, default=4)
    parser.add_argument("--max-relationships", type=int, default=16)
    parser.add_argument("--max-context-characters", type=int, default=9000)
    parser.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--neo4j-username", default=os.getenv("NEO4J_USERNAME", "neo4j"))
    parser.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", "ece1508-local-pass"))
    parser.add_argument("--neo4j-database", default=os.getenv("NEO4J_DATABASE", "neo4j"))
    parser.add_argument("--output", type=Path)
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    store = None
    try:
        if args.mode == "hybrid":
            store = Neo4jStore(
                args.neo4j_uri,
                args.neo4j_username,
                args.neo4j_password,
                args.neo4j_database,
            )
            store.verify_connectivity()
        result = answer_question(
            args.question,
            args.mode,
            store,
            args.db_path,
            args.collection,
            args.embedding_model,
            args.answer_model,
            args.ollama_host,
            args.vector_results,
            args.graph_hops,
            args.relationship_limit,
            args.max_chunks,
            args.max_relationships,
            args.max_context_characters,
        )
    finally:
        if store is not None:
            store.close()

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote answer to {args.output}")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
