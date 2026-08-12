from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.config import Settings

ProgressCallback = Callable[[str, str, str, dict[str, Any]], None]


@dataclass(frozen=True)
class PipelineDependencies:
    build_converter: Callable[[], Any]
    ingest_file: Callable[..., Any]
    extract_all: Callable[..., Any]
    resolve_entities: Callable[..., Any]
    rebuild_vectorstore: Callable[..., Any]
    rebuild_graph: Callable[..., Any]


def load_pipeline_dependencies() -> PipelineDependencies:
    # Heavy ML/database packages are imported only inside the worker process.
    from entity_resolution.pipeline import resolve_entities
    from extractor.pipeline import extract_all
    from graphdb.pipeline import rebuild_graph
    from ingest.docling_config import build_converter
    from ingest.pipeline import ingest_file
    from vectorstore.pipeline import rebuild_vectorstore

    return PipelineDependencies(
        build_converter=build_converter,
        ingest_file=ingest_file,
        extract_all=extract_all,
        resolve_entities=resolve_entities,
        rebuild_vectorstore=rebuild_vectorstore,
        rebuild_graph=rebuild_graph,
    )


def _emit(
    callback: ProgressCallback,
    stage: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    callback("running", stage, message, details or {})


def run_indexing_pipeline(
    uploads: list[dict[str, Any]],
    settings: Settings,
    progress: ProgressCallback,
    dependencies: PipelineDependencies | None = None,
) -> dict[str, Any]:
    deps = dependencies or load_pipeline_dependencies()
    for directory in (
        settings.ingest_dir,
        settings.extractor_dir,
        settings.entity_resolution_dir,
        settings.vectorstore_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    _emit(progress, "ingesting", "Loading the document converter.")
    converter = deps.build_converter()
    ingest_manifests = []
    total = len(uploads)
    for index, upload in enumerate(uploads, 1):
        _emit(
            progress,
            "ingesting",
            f"Ingesting {upload['filename']} ({index}/{total}).",
            {"current": index, "total": total, "filename": upload["filename"]},
        )
        upload_path = Path(upload["path"])
        if not upload_path.is_absolute():
            upload_path = settings.upload_dir / upload_path
        manifest = deps.ingest_file(
            upload_path,
            settings.ingest_dir,
            converter=converter,
        )
        ingest_manifests.append(manifest)

    successful_ingests = [item for item in ingest_manifests if item.status == "ok"]
    issues = [
        f"ingestion failed for {item.source_filename}: {item.error}"
        for item in ingest_manifests
        if item.status != "ok"
    ]
    file_results: dict[str, dict[str, Any]] = {
        item.doc_id: {
            "filename": item.source_filename,
            "doc_id": item.doc_id,
            "ingest_status": item.status,
            "ingest_error": item.error,
            "page_count": item.page_count,
            "extraction_status": None,
            "extraction_error": None,
        }
        for item in ingest_manifests
    }

    if not successful_ingests:
        return {
            "status": "failed",
            "files": list(file_results.values()),
            "issues": issues or ["No uploaded file was ingested successfully."],
            "stages": {
                "ingestion": {
                    "ok": len(successful_ingests),
                    "error": len(ingest_manifests) - len(successful_ingests),
                }
            },
        }

    _emit(
        progress,
        "extracting",
        "Extracting concepts from the ingested corpus.",
        {"uploaded_documents": len(successful_ingests)},
    )
    extraction_summary = deps.extract_all(settings.ingest_dir, settings.extractor_dir)
    extraction_by_id = {item.doc_id: item for item in extraction_summary.manifests}
    for ingest_manifest in ingest_manifests:
        extraction = extraction_by_id.get(ingest_manifest.doc_id)
        if extraction is None:
            if ingest_manifest.status == "ok":
                issues.append(
                    f"no extraction manifest produced for {ingest_manifest.source_filename}"
                )
            continue
        file_results[ingest_manifest.doc_id]["extraction_status"] = extraction.status
        file_results[ingest_manifest.doc_id]["extraction_error"] = extraction.error
        if extraction.status != "ok":
            issues.append(
                f"extraction {extraction.status} for {ingest_manifest.source_filename}"
                + (f": {extraction.error}" if extraction.error else "")
            )

    _emit(progress, "resolving_entities", "Resolving entities across the corpus.")
    entity_manifest = deps.resolve_entities(
        settings.extractor_dir,
        settings.entity_resolution_dir,
    )
    judgment_errors = [item.error for item in entity_manifest.judgments if item.error]
    if entity_manifest.status != "ok":
        issues.append(entity_manifest.error or "entity resolution failed")
    if judgment_errors:
        issues.append(f"{len(judgment_errors)} entity-pair judgment(s) failed")
    if entity_manifest.skipped_files:
        issues.append(
            f"entity resolution skipped {len(entity_manifest.skipped_files)} extractor file(s)"
        )

    _emit(progress, "indexing_vectorstore", "Synchronizing the Chroma vector store.")
    vector_result = deps.rebuild_vectorstore(
        settings.extractor_dir,
        settings.vectorstore_dir,
        settings.entity_resolution_manifest,
    )
    if vector_result.status != "ok":
        issues.append(vector_result.error or "vector-store synchronization failed")
    if vector_result.failed_concept_ids:
        issues.append(
            f"embedding failed for {len(vector_result.failed_concept_ids)} concept(s)"
        )

    _emit(progress, "indexing_graph", "Synchronizing the Neo4j graph.")
    graph_result = deps.rebuild_graph(
        settings.entity_resolution_manifest,
        settings.extractor_dir,
    )
    graph_errors = [item.error for item in graph_result.outcomes if item.error]
    if graph_result.status != "ok":
        issues.append(graph_result.error or "graph synchronization failed")
    if graph_errors:
        issues.append(f"{len(graph_errors)} Neo4j write(s) failed")

    final_status = "partial" if issues else "succeeded"
    return {
        "status": final_status,
        "files": list(file_results.values()),
        "issues": issues,
        "stages": {
            "ingestion": {
                "ok": len(successful_ingests),
                "error": len(ingest_manifests) - len(successful_ingests),
            },
            "extraction": {
                "ok": extraction_summary.ok,
                "partial": extraction_summary.partial,
                "error": extraction_summary.error,
            },
            "entity_resolution": {
                "status": entity_manifest.status,
                "note_count": entity_manifest.note_count,
                "candidate_pair_count": entity_manifest.candidate_pair_count,
                "judged_pair_count": entity_manifest.judged_pair_count,
                "cached_judgment_count": entity_manifest.cached_judgment_count,
                "entity_count": len(entity_manifest.entities),
                "relation_count": len(entity_manifest.relations),
                "judgment_error_count": len(judgment_errors),
            },
            "vectorstore": {
                "status": vector_result.status,
                "note_count": vector_result.note_count,
                "indexed_count": vector_result.indexed_count,
                "reembedded_count": vector_result.reembedded_count,
                "skipped_file_count": len(vector_result.skipped_files),
                "failed_concept_count": len(vector_result.failed_concept_ids),
                "failed_concept_ids": vector_result.failed_concept_ids[:20],
                "error": vector_result.error,
            },
            "graph": {
                "status": graph_result.status,
                "entity_count": graph_result.entity_count,
                "concept_count": graph_result.concept_count,
                "relation_count": graph_result.relation_count,
                "entities_written": graph_result.entities_written,
                "concepts_written": graph_result.concepts_written,
                "relations_written": graph_result.relations_written,
                "write_error_count": len(graph_errors),
                "error": graph_result.error,
            },
        },
    }
