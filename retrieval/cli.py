from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from embeddings.chroma_store import DEFAULT_MODEL
from storage.neo4j_store import Neo4jStore
from .hybrid import hybrid_retrieve


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run hybrid ChromaDB + Neo4j retrieval.")
    parser.add_argument("query")
    parser.add_argument("--db-path", type=Path, default=Path("data/chroma"))
    parser.add_argument("--collection", default="course_materials")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--vector-results", type=int, default=5)
    parser.add_argument("--graph-hops", type=int, choices=(1, 2), default=1)
    parser.add_argument("--relationship-limit", type=int, default=100)
    parser.add_argument(
        "--neo4j-uri",
        default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"),
    )
    parser.add_argument(
        "--neo4j-username",
        default=os.getenv("NEO4J_USERNAME", "neo4j"),
    )
    parser.add_argument(
        "--neo4j-password",
        default=os.getenv("NEO4J_PASSWORD", "ece1508-local-pass"),
    )
    parser.add_argument(
        "--neo4j-database",
        default=os.getenv("NEO4J_DATABASE", "neo4j"),
    )
    parser.add_argument("--output", type=Path)
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    if not args.neo4j_password:
        raise SystemExit(
            "Neo4j password is required. Set NEO4J_PASSWORD or pass "
            "--neo4j-password."
        )

    with Neo4jStore(
        args.neo4j_uri,
        args.neo4j_username,
        args.neo4j_password,
        args.neo4j_database,
    ) as store:
        result = hybrid_retrieve(
            args.query,
            store,
            args.db_path,
            args.collection,
            args.model,
            args.vector_results,
            args.graph_hops,
            args.relationship_limit,
        )

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote retrieval result to {args.output}")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
