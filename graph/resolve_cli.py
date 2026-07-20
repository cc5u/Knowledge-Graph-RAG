from __future__ import annotations

import argparse
import json
from pathlib import Path

from .entity_resolution import resolve_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve conservative entity aliases in extraction JSONL.")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--aliases",
        type=Path,
        default=Path("config/entity_aliases.json"),
    )
    args = parser.parse_args()
    print(
        json.dumps(
            resolve_jsonl(args.input, args.output, args.aliases),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
