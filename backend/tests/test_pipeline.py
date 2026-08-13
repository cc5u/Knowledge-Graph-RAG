from __future__ import annotations

import json
from contextlib import AbstractContextManager

from backend.config import Settings
from backend.pipeline import PipelineDependencies, run_indexing_pipeline


class FakeStore(AbstractContextManager):
    def __init__(self, *args):
        self.replaced = []
        self.notes = []
        self.records = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def replace_documents(self, document_ids):
        self.replaced = document_ids

    def insert_generated_notes(self, records):
        self.notes = records

    def insert_records(self, records):
        self.records = records
        return {"documents": 1, "retrieval_segments": 1}


def _settings(tmp_path) -> Settings:
    return Settings(
        project_root=tmp_path,
        upload_dir=tmp_path / "uploads",
        output_dir=tmp_path / "output",
        neo4j_password="test",
    )


def test_pipeline_runs_architecture1_stages_in_order(tmp_path) -> None:
    calls = []
    upload = tmp_path / "uploads" / "job-1" / "001-lecture.pdf"
    upload.parent.mkdir(parents=True)
    upload.write_bytes(b"pdf")
    chunk = {
        "id": "chunk-1",
        "document_id": "doc-1",
        "source_file": "lecture.pdf",
        "text": "VAE",
    }
    extraction_record = {"document_id": "doc-1", "chunk_id": "chunk-1"}
    note_record = {"document_id": "doc-1", "id": "note-1"}
    stores = []

    def write_parsed(parsed, directory):
        calls.append("write_parsed")
        path = directory / "lecture.parsed.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
        return path, path.with_suffix(".md")

    def write_chunks(chunked, directory):
        calls.append("write_chunks")
        path = directory / "lecture.chunks.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(chunked), encoding="utf-8")
        return path, path.with_suffix(".md")

    def generate_notes(chunks, output, *args):
        calls.append("notes")
        output.write_text(json.dumps(note_record) + "\n", encoding="utf-8")
        return {"processed_this_run": 1}

    def extract(chunks, output, *args):
        calls.append("extract")
        output.write_text(json.dumps(extraction_record) + "\n", encoding="utf-8")
        return {"processed_this_run": 1}

    def store_factory(*args):
        calls.append("neo4j")
        store = FakeStore(*args)
        stores.append(store)
        return store

    deps = PipelineDependencies(
        parse_pdf=lambda *args, **kwargs: calls.append("parse")
        or {"source_file": "001-lecture.pdf"},
        write_parsed=write_parsed,
        chunk_document=lambda *args, **kwargs: calls.append("chunk")
        or {
            "document_id": "doc-1",
            "chunk_count": 1,
            "note_count": 1,
            "chunks": [chunk],
        },
        write_chunks=write_chunks,
        generate_notes=generate_notes,
        extract_knowledge=extract,
        load_extractions=lambda path: [extraction_record],
        load_notes=lambda path: [note_record],
        load_aliases=lambda path: [],
        resolve_records=lambda records, aliases: (
            calls.append("resolve") or records,
            {"records": len(records)},
        ),
        index_chunks=lambda *args: calls.append("chroma") or {"indexed": 1},
        neo4j_store_factory=store_factory,
    )
    events = []
    result = run_indexing_pipeline(
        [
            {
                "filename": "lecture.pdf",
                "path": "job-1/001-lecture.pdf",
                "size_bytes": 3,
            }
        ],
        _settings(tmp_path),
        lambda status, stage, message, details: events.append(stage),
        deps,
    )
    assert result["status"] == "succeeded"
    assert calls == [
        "parse",
        "write_parsed",
        "chunk",
        "write_chunks",
        "notes",
        "extract",
        "resolve",
        "chroma",
        "neo4j",
    ]
    assert events == [
        "parsing",
        "chunking",
        "generating_notes",
        "extracting_graph",
        "resolving_entities",
        "indexing_vectorstore",
        "indexing_graph",
    ]
    assert stores[0].replaced == ["doc-1"]
    assert result["corpus"]["collection"] == "architecture1_course_materials"


def test_pipeline_returns_failed_when_parse_fails(tmp_path) -> None:
    deps = PipelineDependencies(
        parse_pdf=lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("bad PDF")),
        write_parsed=lambda *args: None,
        chunk_document=lambda *args: None,
        write_chunks=lambda *args: None,
        generate_notes=lambda *args: None,
        extract_knowledge=lambda *args: None,
        load_extractions=lambda path: [],
        load_notes=lambda path: [],
        load_aliases=lambda path: [],
        resolve_records=lambda records, aliases: ([], {}),
        index_chunks=lambda *args: None,
        neo4j_store_factory=FakeStore,
    )
    result = run_indexing_pipeline(
        [{"filename": "bad.pdf", "path": "bad.pdf", "size_bytes": 1}],
        _settings(tmp_path),
        lambda *args: None,
        deps,
    )
    assert result["status"] == "failed"
    assert "bad PDF" in result["issues"][0]


def test_note_failure_does_not_block_core_indexes(tmp_path) -> None:
    upload = tmp_path / "uploads" / "job-1" / "001-lecture.pdf"
    upload.parent.mkdir(parents=True)
    upload.write_bytes(b"pdf")

    def write_chunks(chunked, directory):
        path = directory / "lecture.chunks.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(chunked), encoding="utf-8")
        return path, path.with_suffix(".md")

    def extract(chunks, output, *args):
        output.write_text(
            json.dumps({"document_id": "doc-1", "chunk_id": "chunk-1"}) + "\n",
            encoding="utf-8",
        )
        return {"processed_this_run": 1}

    deps = PipelineDependencies(
        parse_pdf=lambda *args, **kwargs: {"source_file": "lecture.pdf"},
        write_parsed=lambda parsed, directory: (
            directory / "lecture.parsed.json",
            directory / "lecture.parsed.md",
        ),
        chunk_document=lambda *args, **kwargs: {
            "document_id": "doc-1",
            "chunk_count": 1,
            "note_count": 1,
            "chunks": [],
        },
        write_chunks=write_chunks,
        generate_notes=lambda *args: (_ for _ in ()).throw(RuntimeError("note failed")),
        extract_knowledge=extract,
        load_extractions=lambda path: [
            {"document_id": "doc-1", "chunk_id": "chunk-1"}
        ],
        load_notes=lambda path: [],
        load_aliases=lambda path: [],
        resolve_records=lambda records, aliases: (records, {}),
        index_chunks=lambda *args: {"indexed": 1},
        neo4j_store_factory=FakeStore,
    )
    result = run_indexing_pipeline(
        [{"filename": "lecture.pdf", "path": "job-1/001-lecture.pdf"}],
        _settings(tmp_path),
        lambda *args: None,
        deps,
    )
    assert result["status"] == "partial"
    assert result["files"][0]["extraction_status"] == "ok"
    assert "note generation failed" in result["issues"][0]
