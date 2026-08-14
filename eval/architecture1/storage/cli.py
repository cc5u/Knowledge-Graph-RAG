from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from notes.generation import load_generated_note_records
from .neo4j_store import Neo4jStore, load_extraction_records


def _add_connection_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--uri",
        default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"),
    )
    parser.add_argument(
        "--username",
        default=os.getenv("NEO4J_USERNAME", "neo4j"),
    )
    parser.add_argument(
        "--password",
        default=os.getenv("NEO4J_PASSWORD"),
        help="Defaults to the NEO4J_PASSWORD environment variable.",
    )
    parser.add_argument(
        "--database",
        default=os.getenv("NEO4J_DATABASE", "neo4j"),
    )


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the local Neo4j knowledge graph.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    insert_parser = subparsers.add_parser("insert", help="Upsert extracted JSONL into Neo4j.")
    insert_parser.add_argument("extraction_jsonl", type=Path)
    insert_parser.add_argument(
        "--notes",
        type=Path,
        help="Generated-note JSONL to persist as Note nodes.",
    )
    insert_parser.add_argument("--batch-size", type=int, default=100)
    insert_parser.add_argument(
        "--replace-documents",
        action="store_true",
        help="Delete the input documents' previous graph records before inserting.",
    )
    _add_connection_arguments(insert_parser)

    stats_parser = subparsers.add_parser("stats", help="Show graph record counts.")
    _add_connection_arguments(stats_parser)
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    if not args.password:
        raise SystemExit(
            "Neo4j password is required. Set NEO4J_PASSWORD or pass --password."
        )

    with Neo4jStore(args.uri, args.username, args.password, args.database) as store:
        if args.command == "insert":
            records = load_extraction_records(args.extraction_jsonl)
            note_records = (
                load_generated_note_records(args.notes)
                if args.notes
                else []
            )
            if args.replace_documents:
                store.replace_documents(
                    sorted(
                        {
                            record["document_id"]
                            for record in [*records, *note_records]
                        }
                    )
                )
            if note_records:
                store.insert_generated_notes(note_records, args.batch_size)
            result = store.insert_records(records, args.batch_size)
            result = {
                "records_read": len(records),
                "notes_read": len(note_records),
                **result,
            }
        else:
            result = store.stats()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
