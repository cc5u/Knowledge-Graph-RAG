"""One-shot scalability diagnostic: feeds the 12-doc eval corpus through
ingest -> extract -> entity_resolution incrementally (1 doc, then 2, ... up to 12),
timing the ingest+extract stage separately from entity_resolution, and recording growth
metrics to eval/scalability/scalability_results.csv.

Note: "ingest+extract" is timed as a single block (time_extract) — there is no separate
ingest-only timer. It can't be reconstructed after the fact either: ingest_file()'s Docling
conversion runs entirely in memory and only writes pages/pictures/manifest to disk in one
burst at the very end (see ingest/pipeline.py), so output file timestamps mark when ingest
finished, not when it started. Getting a real ingest-only number requires adding a
time.monotonic() call between ingest_file() and extract_all() below and rerunning.

As a side effect (not timed), it also rebuilds the vectorstore and graph after every step,
so by step 12 the vault/Neo4j/Chroma hold the complete final state for later eval steps.

Runs inside a backend Docker container (see backend/Dockerfile) — the host has none of
ingest/extractor/entity_resolution's dependencies installed. The api and worker containers
share the same image, but only worker gets GPU/CUDA when backend/compose.nvidia.yaml is
applied (see backend/README.md) — ingest's Docling stage runs on CPU in the api container
even with the nvidia overlay up. Run inside worker for GPU-accelerated (production-matching)
timing, or api only if you deliberately want a CPU-only baseline:
    docker exec ece1508-rag-worker-1 python eval/scalability/check_scalability.py
"""

import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import ollama  # noqa: E402

from backend.config import get_settings  # noqa: E402
from entity_resolution.pipeline import resolve_entities  # noqa: E402
from extractor.pipeline import extract_all  # noqa: E402
from graphdb.client import get_driver  # noqa: E402
from graphdb.pipeline import rebuild_graph  # noqa: E402
from ingest.docling_config import build_converter  # noqa: E402
from ingest.pipeline import ingest_file  # noqa: E402
from vectorstore.pipeline import rebuild_vectorstore  # noqa: E402

CORPUS_DIR = ROOT / "eval" / "scalability" / "corpus"
RESULTS_CSV = ROOT / "eval" / "scalability" / "scalability_results.csv"

DOCS_IN_ORDER = [
    "CH2_Sec1.pdf", "CH2_Sec2.pdf", "CH2_Sec3.pdf",
    "CH3_Sec1.pdf", "CH3_Sec2.pdf", "CH3_Sec3.pdf", "CH3_Sec4.pdf",
    "CH6_Sec1.pdf", "CH6_Sec2.pdf", "CH6_Sec3.pdf", "CH6_Sec4.pdf", "CH6_Sec5.pdf",
]

CSV_COLUMNS = [
    "notes", "time_extract", "time_resolve", "time_total",
    "pages", "pictures", "concepts", "entities", "related_edges", "partof_edges",
    "candidate_pairs", "llm_judge_calls",
]


def _check_prerequisites(driver) -> None:
    try:
        ollama.list()
    except Exception as e:
        raise RuntimeError(f"Ollama is unreachable (checked before starting a 12-step run): {e}")
    driver.verify_connectivity()


def _graph_counts(driver) -> tuple[int, int, int]:
    with driver.session() as session:
        entities = session.run("MATCH (e:Entity) RETURN count(e) AS c").single()["c"]
        related = session.run("MATCH ()-[r:RELATED_TO]->() RETURN count(r) AS c").single()["c"]
        partof = session.run("MATCH ()-[r:PART_OF]->() RETURN count(r) AS c").single()["c"]
    return entities, related, partof


def main() -> None:
    missing = [d for d in DOCS_IN_ORDER if not (CORPUS_DIR / d).exists()]
    if missing:
        raise FileNotFoundError(f"missing corpus docs in {CORPUS_DIR}: {missing}")

    settings = get_settings()
    # mirrors backend/pipeline.py's run_indexing_pipeline: create every stage's output dir
    # upfront rather than relying on each stage to create its own on first write.
    for directory in (
        settings.ingest_dir,
        settings.extractor_dir,
        settings.entity_resolution_dir,
        settings.vectorstore_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    driver = get_driver()
    _check_prerequisites(driver)

    converter = build_converter()  # built once, reused across steps

    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)

        total_pages = 0
        total_pictures = 0

        for i, doc_name in enumerate(DOCS_IN_ORDER, start=1):
            t0 = time.monotonic()
            ingest_manifest = ingest_file(CORPUS_DIR / doc_name, settings.ingest_dir, converter=converter)
            if ingest_manifest.status != "ok":
                print(f"  warning: ingest {doc_name} status={ingest_manifest.status} error={ingest_manifest.error}")
            total_pages += ingest_manifest.page_count
            total_pictures += sum(1 for b in ingest_manifest.blocks if b.kind == "image")
            extract_all(settings.ingest_dir, settings.extractor_dir)
            t1 = time.monotonic()

            er_manifest = resolve_entities(settings.extractor_dir, settings.entity_resolution_dir)
            t2 = time.monotonic()

            rebuild_vectorstore(settings.extractor_dir, settings.vectorstore_dir, settings.entity_resolution_manifest)
            rebuild_graph(settings.entity_resolution_manifest, settings.extractor_dir, driver=driver)

            entities, related_edges, partof_edges = _graph_counts(driver)
            fresh_llm_calls = er_manifest.judged_pair_count - er_manifest.cached_judgment_count

            writer.writerow([
                i, t1 - t0, t2 - t1, t2 - t0,
                total_pages, total_pictures,
                er_manifest.note_count, entities, related_edges, partof_edges,
                er_manifest.candidate_pair_count, fresh_llm_calls,
            ])
            f.flush()

            print(
                f"step {i:2d}/12 ({doc_name}): extract={t1 - t0:6.1f}s resolve={t2 - t1:6.1f}s "
                f"pages={total_pages:3d} pictures={total_pictures:3d} "
                f"concepts={er_manifest.note_count:3d} entities={entities:3d} "
                f"related={related_edges:3d} partof={partof_edges:3d} "
                f"candidate_pairs={er_manifest.candidate_pair_count:3d} fresh_llm_calls={fresh_llm_calls:3d}"
            )

    driver.close()
    print(f"\ndone — results written to {RESULTS_CSV}")


if __name__ == "__main__":
    main()
