import os
from pathlib import Path

from pydantic import ValidationError

from extractor.schema import ConceptNoteDraft, ExtractionManifest
from notes.formatting import parse_note, render_note
from notes.hashing import compute_content_hash
from notes.schema import BatchSummary, ConceptWriteOutcome, NotesResult


def _atomic_write(path: Path, text: str) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


def write_note_for_concept(concept: ConceptNoteDraft, vault_dir: Path) -> ConceptWriteOutcome:
    vault_dir = Path(vault_dir)
    path = vault_dir / f"{concept.concept_id}.md"
    new_text, new_hash = render_note(concept)

    if not path.exists():
        vault_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, new_text)
        return ConceptWriteOutcome(concept_id=concept.concept_id, action="created", path=path)

    parsed = parse_note(path.read_text(encoding="utf-8"))
    if parsed is None:
        return ConceptWriteOutcome(
            concept_id=concept.concept_id,
            action="skipped_conflict",
            path=path,
            reason="unparseable or foreign file",
        )

    on_disk_hash = compute_content_hash(
        concept_id=parsed.concept_id,
        title=parsed.title,
        tags=parsed.tags,
        source_doc_id=parsed.source_doc_id,
        source_pages=parsed.source_pages,
        body_text=parsed.body,
    )
    if on_disk_hash != parsed.generated_content_hash:
        return ConceptWriteOutcome(
            concept_id=concept.concept_id,
            action="skipped_conflict",
            path=path,
            reason="manual edit detected since last generation",
        )

    if new_hash == parsed.generated_content_hash:
        return ConceptWriteOutcome(concept_id=concept.concept_id, action="unchanged", path=path)

    _atomic_write(path, new_text)
    return ConceptWriteOutcome(concept_id=concept.concept_id, action="updated", path=path)


def write_notes_for_document(extraction_manifest_path: Path, vault_dir: Path) -> NotesResult:
    path = Path(extraction_manifest_path)
    vault_dir = Path(vault_dir)

    try:
        manifest = ExtractionManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as e:
        # extractor always names manifests {doc_id}.json, so the stem is the doc_id in the
        # normal case, even though we couldn't validate the file's own contents.
        return NotesResult(
            doc_id=path.stem, status="error", error=f"could not read extraction manifest: {e}"
        )

    doc_id = manifest.doc_id
    concepts = [c for s in manifest.sections if s.status == "ok" for c in s.concepts]
    outcomes = [write_note_for_concept(c, vault_dir) for c in concepts]

    result = NotesResult(doc_id=doc_id, status="ok", outcomes=outcomes)
    for outcome in outcomes:
        if outcome.action == "created":
            result.created += 1
        elif outcome.action == "updated":
            result.updated += 1
        elif outcome.action == "unchanged":
            result.unchanged += 1
        else:
            result.skipped_conflict += 1

    if vault_dir.exists():
        new_concept_ids = {c.concept_id for c in concepts}
        existing_ids = {f.stem for f in vault_dir.glob(f"{doc_id}-*.md")}
        result.orphaned_concept_ids = sorted(existing_ids - new_concept_ids)

    return result


def write_notes_for_all(extractor_output_dir: Path, vault_dir: Path) -> BatchSummary:
    extractor_output_dir = Path(extractor_output_dir)
    vault_dir = Path(vault_dir)
    vault_dir.mkdir(parents=True, exist_ok=True)

    summary = BatchSummary()
    for path in sorted(extractor_output_dir.glob("*.json")):
        result = write_notes_for_document(path, vault_dir)
        summary.results.append(result)
        summary.created += result.created
        summary.updated += result.updated
        summary.unchanged += result.unchanged
        summary.skipped_conflict += result.skipped_conflict
        if result.status == "error":
            summary.errors += 1

    return summary
