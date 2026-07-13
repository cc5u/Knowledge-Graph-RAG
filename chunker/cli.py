from __future__ import annotations

import argparse
from pathlib import Path

from .chunker import chunk_document, load_parsed_document, write_chunks


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create section-aware chunks from parsed PDF JSON.")
    parser.add_argument("parsed_json", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--max-tokens", type=int, default=500)
    parser.add_argument("--min-tokens", type=int, default=100)
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    document = load_parsed_document(args.parsed_json)
    chunked = chunk_document(document, args.max_tokens, args.min_tokens)
    json_path, markdown_path = write_chunks(chunked, args.output_dir)
    print(f"Document: {chunked['source_file']}")
    print(f"Chunks: {chunked['chunk_count']}")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()
