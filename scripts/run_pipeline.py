"""Runs the full pipeline for one or more source documents, wherever they already live on disk,
then re-syncs every downstream stage.

Each stage below is already idempotent (ingest/extractor key off content hashes,
entity_resolution/ caches judgments across runs, vectorstore/ skips re-embedding unchanged notes,
graphdb/ diffs against the existing graph) — this script just calls them in order. Safe to re-run
at any time, including with no new documents given.

Usage:
    scripts/run.ps1 scripts/run_pipeline.py path/to/doc.pdf [more paths...]

    With no paths given, falls back to scanning inbox/ (unused by default — kept for the
    drop-a-file-and-run workflow if you'd rather use that than pass paths directly).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entity_resolution.pipeline import resolve_entities
from extractor.pipeline import extract_all
from graphdb.pipeline import rebuild_graph
from ingest.docling_config import build_converter
from ingest.pipeline import ingest_file, ingest_inbox
from vectorstore.pipeline import rebuild_vectorstore

INBOX = ROOT / "inbox"
OUT_INGEST = ROOT / "output" / "ingest"
OUT_EXTRACTOR = ROOT / "output" / "extractor"
OUT_ENTITY_RES = ROOT / "output" / "entity_resolution"
CHROMA_DIR = ROOT / "output" / "vectorstore" / "chroma"
ER_MANIFEST_PATH = OUT_ENTITY_RES / "resolved_entities.json"


def _ingest_paths(paths: list[Path]) -> tuple[int, int]:
    converter = build_converter()  # built once, reused across paths — avoids reloading the
    # Docling model per document
    ok = error = 0
    for path in paths:
        manifest = ingest_file(path, OUT_INGEST, converter=converter)
        if manifest.status == "ok":
            ok += 1
        else:
            error += 1
            print(f"  ingest error for {path}: {manifest.error}")
    return ok, error


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]

    print("=== 1/5 ingest ===")
    if paths:
        ok, error = _ingest_paths(paths)
    else:
        ingest_summary = ingest_inbox(INBOX, OUT_INGEST)
        ok, error = ingest_summary.ok, ingest_summary.error
    print(f"ok={ok} error={error}")

    print("\n=== 2/5 extractor ===")
    extractor_summary = extract_all(OUT_INGEST, OUT_EXTRACTOR)
    print(f"ok={extractor_summary.ok} partial={extractor_summary.partial} error={extractor_summary.error}")

    print("\n=== 3/5 entity_resolution ===")
    er_manifest = resolve_entities(OUT_EXTRACTOR, OUT_ENTITY_RES)
    print(
        f"status={er_manifest.status} note_count={er_manifest.note_count} "
        f"candidates={er_manifest.candidate_pair_count} "
        f"cached={er_manifest.cached_judgment_count} "
        f"fresh={er_manifest.judged_pair_count - er_manifest.cached_judgment_count} "
        f"entities={len(er_manifest.entities)} relations={len(er_manifest.relations)}"
    )

    print("\n=== 4/5 vectorstore ===")
    vs_result = rebuild_vectorstore(OUT_EXTRACTOR, CHROMA_DIR, ER_MANIFEST_PATH)
    print(
        f"status={vs_result.status} note_count={vs_result.note_count} "
        f"indexed={vs_result.indexed_count} reembedded={vs_result.reembedded_count} "
        f"failed={len(vs_result.failed_concept_ids)}"
    )

    print("\n=== 5/5 graphdb ===")
    graph_result = rebuild_graph(ER_MANIFEST_PATH, OUT_EXTRACTOR)
    print(
        f"status={graph_result.status} entities_written={graph_result.entities_written} "
        f"concepts_written={graph_result.concepts_written} "
        f"relations_written={graph_result.relations_written}"
    )
    n_errors = sum(1 for o in graph_result.outcomes if o.error)
    if n_errors:
        print(f"outcome_errors={n_errors}")

    print("\n=== done ===")


if __name__ == "__main__":
    main()
