from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from chunker.chunker import chunk_document, write_chunks
from embeddings.chroma_store import DEFAULT_MODEL, index_chunks


HEADING_LABELS = {"section_header", "title"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_files_by_hash(data_dir: Path) -> dict[str, Path]:
    return {_sha256(path): path for path in sorted(data_dir.glob("*.pdf"))}


def convert_ingest_manifest(
    manifest: dict[str, Any], source_files: dict[str, Path]
) -> dict[str, Any]:
    """Adapt Architecture2's shared Docling blocks to Architecture1's chunk input."""

    content_hash = manifest["content_hash"]
    source_path = source_files.get(content_hash)
    if source_path is None:
        raise ValueError(
            f"No PDF in the data directory matches content hash {content_hash}"
        )

    blocks_by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in manifest.get("blocks", []):
        text = str(block.get("text") or "").strip()
        if block.get("kind") != "text" or not text:
            continue
        page_number = int(block["page_number"])
        label = block.get("label") or "text"
        converted = {
            "block_index": len(blocks_by_page[page_number]),
            "type": "heading" if label in HEADING_LABELS else "paragraph",
            "text": text,
            "label": label,
        }
        if converted["type"] == "heading":
            converted["heading_level"] = 1
        blocks_by_page[page_number].append(converted)

    return {
        "schema_version": 1,
        "source_file": source_path.name,
        "source_content_hash": content_hash,
        "page_count": int(manifest["page_count"]),
        "parser": "shared_architecture2_docling_blocks",
        "pages": [
            {"page_number": page_number, "blocks": blocks_by_page[page_number]}
            for page_number in range(1, int(manifest["page_count"]) + 1)
        ],
    }


def prepare_corpus(
    ingest_dir: Path,
    data_dir: Path,
    output_dir: Path,
    database_path: Path,
    collection_name: str,
    model_name: str = DEFAULT_MODEL,
    maximum_tokens: int = 350,
    minimum_tokens: int = 100,
) -> dict[str, Any]:
    source_files = source_files_by_hash(data_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    documents = []
    for manifest_path in sorted(ingest_dir.glob("*.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("status") != "ok":
            raise ValueError(f"Ingest manifest is not usable: {manifest_path}")
        parsed = convert_ingest_manifest(manifest, source_files)
        chunked = chunk_document(parsed, maximum_tokens, minimum_tokens)
        chunks_path, _ = write_chunks(chunked, output_dir)
        indexed = index_chunks(
            chunks_path,
            database_path,
            collection_name,
            model_name,
            replace_documents=True,
        )
        documents.append(
            {
                "source_file": parsed["source_file"],
                "chunks": chunked["chunk_count"],
                "indexed": indexed["indexed"],
            }
        )
        print(
            f"{parsed['source_file']}: chunks={chunked['chunk_count']} "
            f"collection_count={indexed['collection_count']}",
            flush=True,
        )

    if not documents:
        raise ValueError(f"No ingest manifests found in {ingest_dir}")
    return {
        "documents": documents,
        "document_count": len(documents),
        "chunk_count": sum(document["chunks"] for document in documents),
        "collection": collection_name,
        "database_path": str(database_path),
        "embedding_model": model_name,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the controlled Architecture1 vector corpus from shared Docling blocks."
    )
    parser.add_argument("--ingest-dir", type=Path, default=Path("output/ingest"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument(
        "--output-dir", type=Path, default=Path("output/architecture1/processed")
    )
    parser.add_argument(
        "--db-path", type=Path, default=Path("output/architecture1/chroma")
    )
    parser.add_argument("--collection", default="architecture1_nomic_prefixed_v1")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-tokens", type=int, default=350)
    parser.add_argument("--min-tokens", type=int, default=100)
    args = parser.parse_args()

    result = prepare_corpus(
        args.ingest_dir,
        args.data_dir,
        args.output_dir,
        args.db_path,
        args.collection,
        args.model,
        args.max_tokens,
        args.min_tokens,
    )
    manifest_path = args.output_dir.parent / "index_manifest.json"
    manifest_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
