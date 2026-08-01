from __future__ import annotations

import argparse
import json
from pathlib import Path

from .chroma_store import DEFAULT_MODEL, index_chunks, query_collection


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Index or inspect PDF chunks in ChromaDB.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    index_parser = subparsers.add_parser("index", help="Embed and upsert a chunk artifact.")
    index_parser.add_argument("chunks_json", type=Path)
    index_parser.add_argument("--db-path", type=Path, default=Path("data/chroma"))
    index_parser.add_argument("--collection", default="course_materials")
    index_parser.add_argument("--model", default=DEFAULT_MODEL)
    index_parser.add_argument("--batch-size", type=int, default=32)
    index_parser.add_argument(
        "--replace-documents",
        action="store_true",
        help=(
            "Delete existing chunks for the input document before indexing. "
            "Use this when chunk boundaries or IDs have changed."
        ),
    )

    query_parser = subparsers.add_parser("query", help="Run a similarity-search smoke test.")
    query_parser.add_argument("query")
    query_parser.add_argument("--db-path", type=Path, default=Path("data/chroma"))
    query_parser.add_argument("--collection", default="course_materials")
    query_parser.add_argument("--model", default=DEFAULT_MODEL)
    query_parser.add_argument("--results", type=int, default=5)
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    if args.command == "index":
        result = index_chunks(
            args.chunks_json,
            args.db_path,
            args.collection,
            args.model,
            args.batch_size,
            args.replace_documents,
        )
    else:
        result = query_collection(
            args.db_path,
            args.collection,
            args.query,
            args.model,
            args.results,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
