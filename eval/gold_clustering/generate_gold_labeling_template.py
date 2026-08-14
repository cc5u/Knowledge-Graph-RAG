"""Generates a CSV template for hand-labeling gold entities over the eval corpus's extracted
concept notes. The filled-in result feeds eval/gold_clustering/evaluate_gold_entities.py.

Runs inside the backend container — extractor/entity_resolution output lives in the `output`
Docker named volume (see backend/compose.yaml), not a host bind mount, so this can't run on
the host. Same execution model as eval/scalability/check_scalability.py:
    docker exec ece1508-rag-worker-1 python eval/gold_clustering/generate_gold_labeling_template.py

Then copy the result out to the host:
    docker cp ece1508-rag-worker-1:/app/eval/gold_clustering/gold_labeling_template.csv eval/gold_clustering/gold_labeling_template.csv

Open eval/gold_clustering/gold_labeling_template.csv and review the `term` column (pre-filled with each note's
title as a starting guess — the canonical terminology name the note is about, e.g. "Binary
Search Tree"). Edit only where needed: normalize wording so notes meant to be the same term use
identical text, and give distinct terms distinct text. Save as eval/gold_clustering/gold_labels.csv (commit it —
unlike eval/scalability/corpus/*.pdf and eval/scalability/plots/*.png, this is small, human-authored gold data, not a
generated/input artifact).

Gold entities are derived (by evaluate_gold_entities.py, not here) as one cluster per distinct
(chapter, term) pair: same chapter + same term -> same_entity, different chapter + same term ->
related, different term -> unrelated. `chapter` in this template is derived automatically, not
hand-labeled, from each note's source PDF filename (via ExtractionManifest.source_filename,
which the corpus's CH{n}_Sec{m}.pdf naming makes recoverable — note.source_doc_id itself is a
content hash, not the filename, so it can't be used for this directly).
"""

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from entity_resolution.schema import EntityResolutionManifest  # noqa: E402
from extractor.loader import load_concepts  # noqa: E402
from extractor.schema import ExtractionManifest  # noqa: E402

OUTPUT_CSV = ROOT / "eval" / "gold_clustering" / "gold_labeling_template.csv"
SNIPPET_CHARS = 200

_CHAPTER_RE = re.compile(r"^(CH\d+)", re.IGNORECASE)

FIELDNAMES = [
    "concept_id", "chapter", "predicted_entity_id", "title",
    "source_doc_id", "source_filename", "body_snippet", "term",
]


def _chapter_for(filename: str) -> str:
    match = _CHAPTER_RE.match(filename)
    return match.group(1).upper() if match else "UNKNOWN"


def _doc_id_to_filename(extractor_dir: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for path in sorted(extractor_dir.glob("*.json")):
        try:
            manifest = ExtractionManifest.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        mapping[manifest.doc_id] = manifest.source_filename
    return mapping


def _predicted_entity_by_concept(manifest_path: Path) -> dict[str, str]:
    if not manifest_path.exists():
        return {}
    manifest = EntityResolutionManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    return {
        concept_id: entity.entity_id
        for entity in manifest.entities
        for concept_id in entity.member_concept_ids
    }


def main() -> None:
    settings = get_settings()
    notes, skipped_files = load_concepts(settings.extractor_dir)
    if skipped_files:
        print(f"warning: skipped {len(skipped_files)} unreadable extractor manifest(s): {skipped_files}")
    if not notes:
        raise SystemExit(f"no concept notes found in {settings.extractor_dir} — run extraction first")

    doc_id_to_filename = _doc_id_to_filename(settings.extractor_dir)
    predicted_entity_by_concept = _predicted_entity_by_concept(settings.entity_resolution_manifest)

    rows = []
    for n in notes:
        filename = doc_id_to_filename.get(n.source_doc_id, "")
        rows.append({
            "concept_id": n.concept_id,
            "chapter": _chapter_for(filename),
            "predicted_entity_id": predicted_entity_by_concept.get(n.concept_id, ""),
            "title": n.title,
            "source_doc_id": n.source_doc_id,
            "source_filename": filename,
            "body_snippet": n.body[:SNIPPET_CHARS].replace("\n", " "),
            "term": n.title,
        })

    rows.sort(key=lambda r: (r["chapter"], r["predicted_entity_id"], r["concept_id"]))

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {len(rows)} rows to {OUTPUT_CSV}")
    print("next: docker cp ece1508-rag-worker-1:/app/eval/gold_clustering/gold_labeling_template.csv eval/gold_clustering/gold_labeling_template.csv")


if __name__ == "__main__":
    main()
