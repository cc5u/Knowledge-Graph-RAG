import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from entity_resolution.blocking import generate_candidate_pairs
from entity_resolution.client import MODEL, call_judgment
from entity_resolution.clustering import build_entities
from entity_resolution.linking import build_relations
from entity_resolution.parsing import JudgmentParseError, parse_judgment
from entity_resolution.prompts import render_judgment_prompt
from entity_resolution.schema import EntityResolutionManifest, PairJudgment
from extractor.schema import ExtractionManifest
from notes.formatting import ParsedNote
from notes.hashing import compute_content_hash

_MANIFEST_FILENAME = "resolved_entities.json"


def _load_previous_manifest(output_dir: Path) -> EntityResolutionManifest | None:
    path = output_dir / _MANIFEST_FILENAME
    if not path.exists():
        return None
    try:
        return EntityResolutionManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError):
        # a corrupt/unreadable previous manifest is treated as absent, not fatal — same
        # tolerant pattern as ingest/pipeline.py and extractor/pipeline.py's _load_manifest.
        return None


def _judgment_cache_key(concept_id_a: str, concept_id_b: str) -> tuple[str, str]:
    return tuple(sorted((concept_id_a, concept_id_b)))


def _load_judgment_cache(previous_manifest: EntityResolutionManifest | None) -> dict[tuple[str, str], PairJudgment]:
    if previous_manifest is None:
        return {}
    # a previously-errored judgment (model call failure, malformed response) is always retried,
    # never perpetuated — only a clean prior judgment is safe to reuse.
    return {
        _judgment_cache_key(j.concept_id_a, j.concept_id_b): j
        for j in previous_manifest.judgments
        if j.error is None
    }


def _load_extractor_notes(extractor_dir: Path) -> tuple[list[ParsedNote], list[str]]:
    notes: list[ParsedNote] = []
    skipped_files: list[str] = []
    for path in sorted(extractor_dir.glob("*.json")):
        try:
            manifest = ExtractionManifest.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValidationError, ValueError):
            skipped_files.append(path.name)
            continue
        for section in manifest.sections:
            if section.status != "ok":
                continue
            for concept in section.concepts:
                notes.append(
                    ParsedNote(
                        concept_id=concept.concept_id,
                        title=concept.title,
                        tags=concept.tags,
                        source_doc_id=concept.source_doc_id,
                        source_pages=concept.source_pages,
                        generated_at=manifest.extracted_at,
                        generated_content_hash=compute_content_hash(
                            concept_id=concept.concept_id,
                            title=concept.title,
                            tags=concept.tags,
                            source_doc_id=concept.source_doc_id,
                            source_pages=concept.source_pages,
                            body_text=concept.body,
                        ),
                        body=concept.body,
                    )
                )
    return notes, skipped_files


def _compute_extractor_content_hash(notes: list[ParsedNote]) -> str:
    payload = "|".join(f"{n.concept_id}:{n.generated_content_hash}" for n in sorted(notes, key=lambda n: n.concept_id))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _judge_pair(note_a: ParsedNote, note_b: ParsedNote) -> PairJudgment:
    try:
        raw = call_judgment(render_judgment_prompt(note_a, note_b))
    except Exception as e:
        return PairJudgment(
            concept_id_a=note_a.concept_id,
            concept_id_b=note_b.concept_id,
            relation="unrelated",
            reason=None,
            error=f"model call failed: {e}",
        )

    try:
        parsed = parse_judgment(raw)
    except JudgmentParseError as e:
        return PairJudgment(
            concept_id_a=note_a.concept_id,
            concept_id_b=note_b.concept_id,
            relation="unrelated",
            reason=None,
            error=str(e),
        )

    return PairJudgment(
        concept_id_a=note_a.concept_id,
        concept_id_b=note_b.concept_id,
        relation=parsed.relation,
        reason=parsed.reason,
        error=None,
    )


def _write_manifest(output_dir: Path, manifest: EntityResolutionManifest) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    final_path = output_dir / _MANIFEST_FILENAME
    tmp_path = final_path.with_suffix(".json.tmp")
    tmp_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_path, final_path)


def resolve_entities(extractor_dir: Path, output_dir: Path) -> EntityResolutionManifest:
    extractor_dir = Path(extractor_dir)
    output_dir = Path(output_dir)

    notes, skipped_files = _load_extractor_notes(extractor_dir)

    if not notes:
        manifest = EntityResolutionManifest(
            generated_at=datetime.now(timezone.utc),
            model=MODEL,
            note_count=0,
            candidate_pair_count=0,
            judged_pair_count=0,
            cached_judgment_count=0,
            entities=[],
            relations=[],
            judgments=[],
            skipped_files=skipped_files,
            extractor_content_hash=None,
            status="ok",
        )
        _write_manifest(output_dir, manifest)
        return manifest

    candidate_pairs = generate_candidate_pairs(notes)
    notes_by_id = {n.concept_id: n for n in notes}

    previous_manifest = _load_previous_manifest(output_dir)
    judgment_cache = _load_judgment_cache(previous_manifest)

    judgments: list[PairJudgment] = []
    cached_judgment_count = 0
    for p in candidate_pairs:
        cached = judgment_cache.get(_judgment_cache_key(p.concept_id_a, p.concept_id_b))
        if cached is not None:
            judgments.append(cached)
            cached_judgment_count += 1
        else:
            judgments.append(_judge_pair(notes_by_id[p.concept_id_a], notes_by_id[p.concept_id_b]))

    previous_entities = previous_manifest.entities if previous_manifest else []
    entities, concept_to_entity = build_entities(notes, judgments, previous_entities)
    relations = build_relations(judgments, concept_to_entity)

    manifest = EntityResolutionManifest(
        generated_at=datetime.now(timezone.utc),
        model=MODEL,
        note_count=len(notes),
        candidate_pair_count=len(candidate_pairs),
        judged_pair_count=len(judgments),
        cached_judgment_count=cached_judgment_count,
        entities=entities,
        relations=relations,
        judgments=judgments,
        skipped_files=skipped_files,
        extractor_content_hash=_compute_extractor_content_hash(notes),
        status="ok",
    )
    _write_manifest(output_dir, manifest)
    return manifest
