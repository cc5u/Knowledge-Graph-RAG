from __future__ import annotations

import argparse
import json
from pathlib import Path

from model_config import GENERATION_MODEL
from .extraction import extract_knowledge


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract graph-ready entities and relationships with Ollama.")
    parser.add_argument("chunks_json", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/extractions/knowledge.jsonl"))
    parser.add_argument("--model", default=GENERATION_MODEL)
    parser.add_argument("--host", default="http://localhost:11434")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--no-resume", action="store_true")
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    result = extract_knowledge(
        args.chunks_json,
        args.output,
        args.model,
        args.host,
        args.limit,
        not args.no_resume,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
