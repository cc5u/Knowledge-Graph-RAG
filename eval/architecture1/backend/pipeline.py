from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.config import Settings


ProgressCallback = Callable[[str, str, str, dict[str, Any]], None]


@dataclass(frozen=True)
class PipelineDependencies:
    parse_pdf: Callable[..., dict[str, Any]]
    write_parsed: Callable[..., tuple[Path, Path]]
    chunk_document: Callable[..., dict[str, Any]]
    write_chunks: Callable[..., tuple[Path, Path]]
    generate_notes: Callable[..., dict[str, Any]]
    extract_knowledge: Callable[..., dict[str, Any]]
    load_extractions: Callable[[Path], list[dict[str, Any]]]
    load_notes: Callable[[Path], list[dict[str, Any]]]
    load_aliases: Callable[[Path | None], list[dict[str, Any]]]
    resolve_records: Callable[..., tuple[list[dict[str, Any]], dict[str, Any]]]
    index_chunks: Callable[..., dict[str, Any]]
    neo4j_store_factory: Callable[..., Any]


def load_pipeline_dependencies() -> PipelineDependencies:
    from chunker.chunker import chunk_document, write_chunks
    from embeddings.chroma_store import index_chunks
    from graph.entity_resolution import load_alias_config, resolve_records
    from graph.extraction import extract_knowledge
    from notes.generation import generate_notes, load_generated_note_records
    from parser.docling_parser import parse_pdf_docling, write_docling_outputs
    from storage.neo4j_store import Neo4jStore, load_extraction_records

    return PipelineDependencies(
        parse_pdf=parse_pdf_docling,
        write_parsed=write_docling_outputs,
        chunk_document=chunk_document,
        write_chunks=write_chunks,
        generate_notes=generate_notes,
        extract_knowledge=extract_knowledge,
        load_extractions=load_extraction_records,
        load_notes=load_generated_note_records,
        load_aliases=load_alias_config,
        resolve_records=resolve_records,
        index_chunks=index_chunks,
        neo4j_store_factory=Neo4jStore,
    )


def _emit(
    callback: ProgressCallback,
    stage: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    callback("running", stage, message, details or {})


def _artifact_stem(filename: str) -> str:
    return Path(filename).stem


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def _all_records(
    paths: list[Path], loader: Callable[[Path], list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in paths:
        records.extend(loader(path))
    return records


def run_indexing_pipeline(
    uploads: list[dict[str, Any]],
    settings: Settings,
    progress: ProgressCallback,
    dependencies: PipelineDependencies | None = None,
) -> dict[str, Any]:
    """Run Architecture 1 and synchronize its isolated Chroma/Neo4j stores."""

    deps = dependencies or load_pipeline_dependencies()
    for directory in (
        settings.parsed_dir,
        settings.chunks_dir,
        settings.notes_dir,
        settings.extraction_dir,
        settings.resolved_path.parent,
        settings.vectorstore_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    issues: list[str] = []
    files: list[dict[str, Any]] = []
    successful_chunk_paths: list[Path] = []
    total = len(uploads)

    for index, upload in enumerate(uploads, 1):
        filename = str(upload["filename"])
        record: dict[str, Any] = {
            "filename": filename,
            "parse_status": "pending",
            "chunk_status": "pending",
            "notes_status": "pending" if settings.generate_notes else "disabled",
            "extraction_status": "pending",
        }
        files.append(record)
        path = Path(str(upload["path"]))
        if not path.is_absolute():
            path = settings.upload_dir / path
        try:
            _emit(
                progress,
                "parsing",
                f"Parsing {filename} ({index}/{total}).",
                {"current": index, "total": total, "filename": filename},
            )
            parsed = deps.parse_pdf(
                path,
                pipeline=settings.docling_pipeline,
                device=settings.docling_device,
                num_threads=settings.docling_threads,
                vlm_preset=settings.docling_vlm_preset,
                vlm_engine=settings.docling_vlm_engine,
            )
            # Queue storage names are prefixed; provenance should retain the user filename.
            parsed["source_file"] = filename
            parsed_path, _ = deps.write_parsed(parsed, settings.parsed_dir)
            record.update(parse_status="ok", parsed_path=str(parsed_path))

            _emit(progress, "chunking", f"Creating retrieval units for {filename}.")
            chunked = deps.chunk_document(
                parsed,
                settings.maximum_tokens,
                settings.minimum_tokens,
                parent_max_tokens=settings.parent_max_tokens,
            )
            chunks_path, _ = deps.write_chunks(chunked, settings.chunks_dir)
            successful_chunk_paths.append(chunks_path)
            record.update(
                chunk_status="ok",
                chunks_path=str(chunks_path),
                chunk_count=int(chunked.get("chunk_count", 0)),
                note_unit_count=int(chunked.get("note_count", 0)),
                document_id=chunked.get("document_id"),
            )

            if settings.generate_notes:
                _emit(progress, "generating_notes", f"Generating notes for {filename}.")
                notes_path = settings.notes_dir / (
                    _artifact_stem(filename) + ".generated-notes.jsonl"
                )
                # Notes are presentation artifacts, not a dependency of vector/graph RAG.
                # Rebuild them cleanly, but let core indexing continue if generation fails.
                notes_path.unlink(missing_ok=True)
                try:
                    note_result = deps.generate_notes(
                        chunks_path,
                        notes_path,
                        settings.generation_model,
                        settings.ollama_host,
                        None,
                        False,
                    )
                    record.update(
                        notes_status="ok",
                        notes_path=str(notes_path),
                        generated_notes=note_result.get("processed_this_run", 0),
                    )
                except Exception as error:
                    record.update(notes_status="error", notes_error=str(error))
                    issues.append(f"note generation failed for {filename}: {error}")

            _emit(progress, "extracting_graph", f"Extracting graph facts for {filename}.")
            extraction_path = settings.extraction_dir / (
                _artifact_stem(filename) + ".knowledge.jsonl"
            )
            extraction_result = deps.extract_knowledge(
                chunks_path,
                extraction_path,
                settings.generation_model,
                settings.ollama_host,
                None,
                False,
            )
            record.update(
                extraction_status="ok",
                extraction_path=str(extraction_path),
                extracted_chunks=extraction_result.get("processed_this_run", 0),
            )
        except Exception as error:
            failed_stage = next(
                key.removesuffix("_status")
                for key, value in record.items()
                if key.endswith("_status") and value == "pending"
            )
            record[f"{failed_stage}_status"] = "error"
            record["error"] = str(error)
            issues.append(f"{failed_stage} failed for {filename}: {error}")

    if not successful_chunk_paths:
        return {
            "status": "failed",
            "architecture": "architecture1",
            "files": files,
            "issues": issues or ["No PDF produced retrieval chunks."],
        }

    _emit(progress, "resolving_entities", "Resolving entities across the corpus.")
    extraction_paths = sorted(settings.extraction_dir.glob("*.knowledge.jsonl"))
    raw_records = _all_records(extraction_paths, deps.load_extractions)
    alias_path = settings.project_root / "config" / "entity_aliases.json"
    aliases = deps.load_aliases(alias_path if alias_path.exists() else None)
    resolved, resolution_diagnostics = deps.resolve_records(raw_records, aliases)
    _write_jsonl(settings.resolved_path, resolved)

    _emit(progress, "indexing_vectorstore", "Synchronizing Architecture 1 Chroma.")
    vector_results = []
    for chunks_path in sorted(settings.chunks_dir.glob("*.chunks.json")):
        vector_results.append(
            deps.index_chunks(
                chunks_path,
                settings.vectorstore_dir,
                settings.collection_name,
                settings.embedding_model,
                32,
                True,
            )
        )

    _emit(progress, "indexing_graph", "Synchronizing Architecture 1 Neo4j.")
    note_paths = (
        sorted(settings.notes_dir.glob("*.generated-notes.jsonl"))
        if settings.generate_notes
        else []
    )
    note_records = _all_records(note_paths, deps.load_notes)
    document_ids = sorted(
        {
            str(record["document_id"])
            for record in [*resolved, *note_records]
            if record.get("document_id")
        }
    )
    if not settings.neo4j_password:
        raise ValueError("NEO4J_PASSWORD is required by the Architecture 1 worker")
    with deps.neo4j_store_factory(
        settings.neo4j_uri,
        settings.neo4j_username,
        settings.neo4j_password,
        settings.neo4j_database,
    ) as store:
        store.replace_documents(document_ids)
        if note_records:
            store.insert_generated_notes(note_records)
        graph_stats = store.insert_records(resolved)

    status = "partial" if issues else "succeeded"
    return {
        "status": status,
        "architecture": "architecture1",
        "files": files,
        "issues": issues,
        "corpus": {
            "documents": len(document_ids),
            "extraction_records": len(resolved),
            "generated_notes": len(note_records),
            "collection": settings.collection_name,
            "vectorstore": str(settings.vectorstore_dir),
            "vector_results": vector_results,
            "graph": graph_stats,
            "entity_resolution": resolution_diagnostics,
        },
    }
