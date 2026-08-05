import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from docling.datamodel.base_models import ConversionStatus
from docling.document_converter import DocumentConverter
from pydantic import ValidationError

from ingest.convert import convert_document
from ingest.docling_config import build_converter
from ingest.hashing import content_hash, doc_id_for, hash_bytes
from ingest.schema import IngestManifest

SUPPORTED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".heic": "image/heic",
}

_OK_STATUSES = {ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS}


@dataclass
class BatchSummary:
    ok: int = 0
    error: int = 0
    manifests: list[IngestManifest] = field(default_factory=list)


def _manifest_path(output_dir: Path, doc_id: str) -> Path:
    return output_dir / f"{doc_id}.json"


def _doc_dir(output_dir: Path, doc_id: str) -> Path:
    return output_dir / doc_id


def _write_manifest(output_dir: Path, manifest: IngestManifest) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    final_path = _manifest_path(output_dir, manifest.doc_id)
    tmp_path = final_path.with_suffix(".json.tmp")
    # write-then-rename: a crash mid-write must never leave a corrupt/partial manifest at
    # final_path, since that would poison the idempotency check on every future run.
    tmp_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_path, final_path)


def _load_manifest(output_dir: Path, doc_id: str) -> IngestManifest | None:
    path = _manifest_path(output_dir, doc_id)
    if not path.exists():
        return None
    try:
        return IngestManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError):
        # a corrupt/unreadable cached manifest is treated as absent, not fatal — the
        # caller will just re-process and overwrite it.
        return None


def _error_manifest(
    doc_id: str, path: Path, source_hash: str, mime_type: str, error: str
) -> IngestManifest:
    return IngestManifest(
        doc_id=doc_id,
        source_path=str(path),
        source_filename=path.name,
        content_hash=source_hash,
        mime_type=mime_type,
        ingested_at=datetime.now(timezone.utc),
        page_count=0,
        pages=[],
        blocks=[],
        status="error",
        error=error,
    )


def ingest_file(
    path: Path,
    output_dir: Path,
    converter: DocumentConverter | None = None,
    backend: str | None = None,
) -> IngestManifest:
    path = Path(path)
    output_dir = Path(output_dir)
    ext = path.suffix.lower()
    mime_type = SUPPORTED_EXTENSIONS.get(ext, "application/octet-stream")

    try:
        source_hash = content_hash(path)
    except OSError as e:
        # can't even read the file — still surface a visible failure, keyed off the path
        fallback_id = doc_id_for(hash_bytes(str(path).encode()))
        manifest = _error_manifest(fallback_id, path, "", mime_type, f"could not read file: {e}")
        _write_manifest(output_dir, manifest)
        return manifest

    doc_id = doc_id_for(source_hash)

    existing = _load_manifest(output_dir, doc_id)
    if existing is not None and existing.status == "ok" and existing.content_hash == source_hash:
        return existing

    if ext not in SUPPORTED_EXTENSIONS:
        manifest = _error_manifest(
            doc_id, path, source_hash, mime_type, f"unsupported file type: {ext or '(no extension)'}"
        )
        _write_manifest(output_dir, manifest)
        return manifest

    try:
        active_converter = converter or build_converter(backend)
        result = active_converter.convert(path, raises_on_error=False)
        if result.status not in _OK_STATUSES:
            error_detail = "; ".join(e.error_message for e in result.errors) or str(result.status)
            raise RuntimeError(f"docling conversion {result.status.value}: {error_detail}")

        pages, blocks = convert_document(result.document, _doc_dir(output_dir, doc_id))
        manifest = IngestManifest(
            doc_id=doc_id,
            source_path=str(path),
            source_filename=path.name,
            content_hash=source_hash,
            mime_type=mime_type,
            ingested_at=datetime.now(timezone.utc),
            page_count=len(pages),
            pages=pages,
            blocks=blocks,
            status="ok",
        )
    except Exception as e:
        manifest = _error_manifest(doc_id, path, source_hash, mime_type, str(e))

    _write_manifest(output_dir, manifest)
    return manifest


def ingest_inbox(inbox_dir: Path, output_dir: Path, backend: str | None = None) -> BatchSummary:
    inbox_dir = Path(inbox_dir)
    output_dir = Path(output_dir)
    summary = BatchSummary()
    converter = build_converter(backend)

    for path in sorted(inbox_dir.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        manifest = ingest_file(path, output_dir, converter=converter)
        summary.manifests.append(manifest)
        if manifest.status == "ok":
            summary.ok += 1
        else:
            summary.error += 1

    return summary
