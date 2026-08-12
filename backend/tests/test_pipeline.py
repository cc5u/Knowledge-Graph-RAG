from __future__ import annotations

from types import SimpleNamespace

from backend.config import Settings
from backend.pipeline import PipelineDependencies, run_indexing_pipeline


class Dumpable(SimpleNamespace):
    def model_dump(self, mode="python"):
        return dict(vars(self))


def _settings(tmp_path) -> Settings:
    return Settings(
        project_root=tmp_path,
        upload_dir=tmp_path / "uploads",
        output_dir=tmp_path / "output",
        redis_url="redis://test/0",
    )


def test_pipeline_runs_five_stages_in_order(tmp_path) -> None:
    calls = []
    ingested_paths = []
    ingest = Dumpable(
        doc_id="doc-1",
        source_filename="lecture.pdf",
        status="ok",
        error=None,
        page_count=3,
    )
    extraction = Dumpable(doc_id="doc-1", status="ok", error=None)
    entity = Dumpable(
        status="ok",
        error=None,
        note_count=1,
        candidate_pair_count=0,
        judged_pair_count=0,
        cached_judgment_count=0,
        entities=[object()],
        relations=[],
        judgments=[],
        skipped_files=[],
    )
    vector = Dumpable(
        status="ok",
        error=None,
        note_count=1,
        indexed_count=1,
        reembedded_count=1,
        skipped_files=[],
        failed_concept_ids=[],
    )
    graph = Dumpable(
        status="ok",
        error=None,
        outcomes=[],
        entity_count=1,
        concept_count=1,
        relation_count=0,
        entities_written=1,
        concepts_written=1,
        relations_written=0,
    )

    dependencies = PipelineDependencies(
        build_converter=lambda: calls.append("converter") or object(),
        ingest_file=lambda path, *args, **kwargs: (
            calls.append("ingest") or ingested_paths.append(path) or ingest
        ),
        extract_all=lambda *args: (
            calls.append("extract")
            or SimpleNamespace(manifests=[extraction], ok=1, partial=0, error=0)
        ),
        resolve_entities=lambda *args: calls.append("resolve") or entity,
        rebuild_vectorstore=lambda *args: calls.append("vector") or vector,
        rebuild_graph=lambda *args: calls.append("graph") or graph,
    )
    progress_events = []

    result = run_indexing_pipeline(
        [
            {
                "filename": "lecture.pdf",
                "path": "job-1/lecture.pdf",
                "size_bytes": 100,
            }
        ],
        _settings(tmp_path),
        lambda status, stage, message, details: progress_events.append(stage),
        dependencies,
    )

    assert result["status"] == "succeeded"
    assert result["issues"] == []
    assert calls == ["converter", "ingest", "extract", "resolve", "vector", "graph"]
    assert ingested_paths == [tmp_path / "uploads" / "job-1" / "lecture.pdf"]
    assert progress_events == [
        "ingesting",
        "ingesting",
        "extracting",
        "resolving_entities",
        "indexing_vectorstore",
        "indexing_graph",
    ]


def test_pipeline_stops_when_every_upload_fails_ingestion(tmp_path) -> None:
    calls = []
    failed_ingest = Dumpable(
        doc_id="doc-1",
        source_filename="broken.pdf",
        status="error",
        error="conversion failed",
        page_count=0,
    )
    dependencies = PipelineDependencies(
        build_converter=lambda: object(),
        ingest_file=lambda *args, **kwargs: failed_ingest,
        extract_all=lambda *args: calls.append("extract"),
        resolve_entities=lambda *args: calls.append("resolve"),
        rebuild_vectorstore=lambda *args: calls.append("vector"),
        rebuild_graph=lambda *args: calls.append("graph"),
    )

    result = run_indexing_pipeline(
        [
            {
                "filename": "broken.pdf",
                "path": str(tmp_path / "broken.pdf"),
                "size_bytes": 1,
            }
        ],
        _settings(tmp_path),
        lambda *args: None,
        dependencies,
    )

    assert result["status"] == "failed"
    assert "conversion failed" in result["issues"][0]
    assert calls == []
