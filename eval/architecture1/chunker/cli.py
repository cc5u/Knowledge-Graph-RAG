from __future__ import annotations

import argparse
from pathlib import Path

from .chunker import chunk_document, load_parsed_document, write_chunks
from .docling_chunker import DEFAULT_TOKENIZER_MODEL


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create section-aware chunks from parsed PDF JSON.")
    parser.add_argument("parsed_json", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--max-tokens", type=int, default=350)
    parser.add_argument("--min-tokens", type=int, default=100)
    parser.add_argument("--parent-max-tokens", type=int, default=1200)
    parser.add_argument(
        "--tokenizer-model",
        "--embedding-model",
        dest="tokenizer_model",
        default=DEFAULT_TOKENIZER_MODEL,
        help="Tokenizer used only to enforce Docling HybridChunker token limits.",
    )
    parser.add_argument(
        "--no-merge-peers",
        action="store_true",
        help="Do not merge undersized adjacent Docling chunks.",
    )
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    document = load_parsed_document(args.parsed_json)
    chunked = chunk_document(
        document,
        args.max_tokens,
        args.min_tokens,
        parent_max_tokens=args.parent_max_tokens,
        embedding_model=args.tokenizer_model,
        merge_peers=not args.no_merge_peers,
    )
    json_path, markdown_path = write_chunks(chunked, args.output_dir)
    print(f"Document: {chunked['source_file']}")
    if "note_count" in chunked:
        print(f"Parent note units: {chunked['note_count']}")
        print(
            "Oversized atomic chunks: "
            f"{chunked['oversized_chunk_count']}"
        )
    print(f"Chunks: {chunked['chunk_count']}")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()
