from __future__ import annotations

import argparse
import json
from pathlib import Path

from .generation import (
    DEFAULT_NOTE_MODEL,
    generate_notes,
    load_generated_note_records,
    render_generated_notes,
)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate grounded study notes from parent source units."
    )
    parser.add_argument("chunks_json", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/extractions/generated-notes.jsonl"),
    )
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--model", default=DEFAULT_NOTE_MODEL)
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--no-resume", action="store_true")
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    result = generate_notes(
        args.chunks_json,
        args.output,
        args.model,
        args.host,
        args.limit,
        not args.no_resume,
    )
    markdown_path = args.markdown or args.output.with_suffix(".md")
    records = load_generated_note_records(args.output)
    render_generated_notes(records, markdown_path)
    print(json.dumps({**result, "markdown": str(markdown_path)}, indent=2))


if __name__ == "__main__":
    main()
