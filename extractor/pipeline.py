import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from extractor.chunking import Section, split_into_sections
from extractor.client import MODEL, call_text, call_vision
from extractor.parsing import ConceptParseError, parse_concepts
from extractor.prompts import render_section_prompt, render_vision_prompt
from extractor.schema import ConceptNoteDraft, ExtractionManifest, SectionExtractionResult
from ingest.schema import ImageBlock, IngestManifest


@dataclass
class BatchSummary:
    ok: int = 0
    partial: int = 0
    error: int = 0
    manifests: list[ExtractionManifest] = field(default_factory=list)


def _manifest_path(output_dir: Path, doc_id: str) -> Path:
    return output_dir / f"{doc_id}.json"


def _write_manifest(output_dir: Path, manifest: ExtractionManifest) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    final_path = _manifest_path(output_dir, manifest.doc_id)
    tmp_path = final_path.with_suffix(".json.tmp")
    # write-then-rename: a crash mid-write must never leave a corrupt/partial manifest at
    # final_path, since that would poison the idempotency check on every future run.
    tmp_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_path, final_path)


def _load_manifest(output_dir: Path, doc_id: str) -> ExtractionManifest | None:
    path = _manifest_path(output_dir, doc_id)
    if not path.exists():
        return None
    try:
        return ExtractionManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError):
        # a corrupt/unreadable cached manifest is treated as absent, not fatal — the
        # caller will just re-process and overwrite it.
        return None


def _error_manifest(
    doc_id: str,
    source_ingest_manifest: str,
    source_content_hash: str,
    source_filename: str,
    error: str,
) -> ExtractionManifest:
    return ExtractionManifest(
        doc_id=doc_id,
        source_ingest_manifest=source_ingest_manifest,
        source_content_hash=source_content_hash,
        source_filename=source_filename,
        model=MODEL,
        extracted_at=datetime.now(timezone.utc),
        sections=[],
        status="error",
        error=error,
    )


def _extract_section(doc_id: str, section_index: int, section: Section) -> SectionExtractionResult:
    try:
        image_descriptions: dict[str, str] = {}
        for block in section.blocks:
            if not isinstance(block, ImageBlock):
                continue
            try:
                image_descriptions[block.image_path] = call_vision(
                    render_vision_prompt(section, block), block.image_path
                )
            except Exception as e:
                # a figure that couldn't be described should still be visible to the model
                # as "something was here", not silently vanish from its context.
                image_descriptions[block.image_path] = f"[figure description unavailable: {e}]"

        prompt = render_section_prompt(doc_id, section, image_descriptions)

        try:
            raw = call_text(prompt)
        except Exception as e:
            return SectionExtractionResult(
                heading=section.heading,
                status="error",
                error=f"model call failed: {e}",
                raw_model_output=None,
                concepts=[],
            )

        try:
            raw_concepts = parse_concepts(raw)
        except ConceptParseError as e:
            return SectionExtractionResult(
                heading=section.heading,
                status="error",
                error=str(e),
                raw_model_output=raw,
                concepts=[],
            )

        concepts = [
            ConceptNoteDraft(
                concept_id=f"{doc_id}-{section_index:03d}-{concept_index:02d}",
                title=raw_concept.title,
                body=raw_concept.body,
                tags=raw_concept.tags,
                source_doc_id=doc_id,
                source_pages=section.pages,
            )
            for concept_index, raw_concept in enumerate(raw_concepts)
        ]

        return SectionExtractionResult(
            heading=section.heading,
            status="ok",
            error=None,
            raw_model_output=raw if not concepts else None,
            concepts=concepts,
        )
    except Exception as e:
        return SectionExtractionResult(
            heading=section.heading,
            status="error",
            error=f"unexpected error: {e}",
            raw_model_output=None,
            concepts=[],
        )


def extract_document(ingest_manifest_path: Path, output_dir: Path) -> ExtractionManifest:
    path = Path(ingest_manifest_path)
    output_dir = Path(output_dir)

    try:
        ingest_manifest = IngestManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as e:
        # ingest always names manifests {doc_id}.json, so the stem is the doc_id in the
        # normal case, even though we couldn't validate the file's own contents.
        manifest = _error_manifest(
            path.stem, str(path), "", path.stem, f"could not read ingest manifest: {e}"
        )
        _write_manifest(output_dir, manifest)
        return manifest

    doc_id = ingest_manifest.doc_id

    existing = _load_manifest(output_dir, doc_id)
    if (
        existing is not None
        and existing.status == "ok"
        and existing.source_content_hash == ingest_manifest.content_hash
        and existing.model == MODEL
    ):
        return existing

    if ingest_manifest.status == "error":
        manifest = _error_manifest(
            doc_id,
            str(path),
            ingest_manifest.content_hash,
            ingest_manifest.source_filename,
            f"source ingest manifest has status=error: {ingest_manifest.error}",
        )
        _write_manifest(output_dir, manifest)
        return manifest

    sections = split_into_sections(ingest_manifest.blocks)
    if not sections:
        manifest = _error_manifest(
            doc_id,
            str(path),
            ingest_manifest.content_hash,
            ingest_manifest.source_filename,
            "ingest manifest contained no extractable blocks",
        )
        _write_manifest(output_dir, manifest)
        return manifest

    section_results = [
        _extract_section(doc_id, i, section) for i, section in enumerate(sections)
    ]

    ok_count = sum(1 for r in section_results if r.status == "ok")
    if ok_count == len(section_results):
        status = "ok"
    elif ok_count == 0:
        status = "error"
    else:
        status = "partial"

    manifest = ExtractionManifest(
        doc_id=doc_id,
        source_ingest_manifest=str(path),
        source_content_hash=ingest_manifest.content_hash,
        source_filename=ingest_manifest.source_filename,
        model=MODEL,
        extracted_at=datetime.now(timezone.utc),
        sections=section_results,
        status=status,
    )
    _write_manifest(output_dir, manifest)
    return manifest


def extract_all(ingest_dir: Path, output_dir: Path) -> BatchSummary:
    ingest_dir = Path(ingest_dir)
    output_dir = Path(output_dir)
    summary = BatchSummary()

    for path in sorted(ingest_dir.glob("*.json")):
        manifest = extract_document(path, output_dir)
        summary.manifests.append(manifest)
        if manifest.status == "ok":
            summary.ok += 1
        elif manifest.status == "partial":
            summary.partial += 1
        else:
            summary.error += 1

    return summary
