from __future__ import annotations

import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend import queueing
from backend.config import Settings
from backend.main import create_app
from rag.schema import RagAnswer


def _settings(tmp_path) -> Settings:
    return Settings(
        project_root=tmp_path,
        upload_dir=tmp_path / "uploads",
        output_dir=tmp_path / "output",
        redis_url="redis://test/0",
        max_upload_bytes=16,
        sse_poll_seconds=0.001,
    )


def test_openapi_describes_uploads_as_binary_files(tmp_path) -> None:
    schema = create_app(_settings(tmp_path)).openapi()
    request_schema = schema["components"]["schemas"][
        "Body_create_indexing_job_api_v1_indexing_jobs_post"
    ]

    assert request_schema["properties"]["files"]["items"] == {
        "type": "string",
        "format": "binary",
    }


def test_upload_enqueues_job_and_sanitizes_filename(tmp_path, monkeypatch) -> None:
    captured = {}

    def fake_enqueue(job_id, uploads, settings):
        captured.update(job_id=job_id, uploads=uploads, settings=settings)
        return SimpleNamespace(id=job_id)

    monkeypatch.setattr(queueing, "enqueue_indexing_job", fake_enqueue)
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.post(
        "/api/v1/indexing-jobs",
        files={"files": ("../lecture one.pdf", b"pdf-data", "application/pdf")},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["files"] == [{"filename": "lecture_one.pdf", "size_bytes": 8}]
    stored = captured["uploads"][0]
    assert stored["filename"] == "lecture_one.pdf"
    assert stored["path"] == f"{payload['job_id']}/001-lecture_one.pdf"
    assert (
        tmp_path / "uploads" / payload["job_id"] / "001-lecture_one.pdf"
    ).read_bytes() == b"pdf-data"


def test_upload_rejects_unsupported_extension_before_enqueue(
    tmp_path, monkeypatch
) -> None:
    called = False

    def fake_enqueue(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(queueing, "enqueue_indexing_job", fake_enqueue)
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.post(
        "/api/v1/indexing-jobs",
        files={"files": ("notes.txt", b"notes", "text/plain")},
    )

    assert response.status_code == 415
    assert called is False
    assert not (tmp_path / "uploads").exists()


def test_upload_rejects_file_over_size_limit_and_cleans_job_directory(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(queueing, "enqueue_indexing_job", lambda *args, **kwargs: None)
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))

    response = client.post(
        "/api/v1/indexing-jobs",
        files={"files": ("large.pdf", b"x" * 17, "application/pdf")},
    )

    assert response.status_code == 413
    assert list(settings.upload_dir.glob("*")) == []


def test_job_status_returns_not_found(tmp_path, monkeypatch) -> None:
    def missing(*args, **kwargs):
        raise queueing.JobNotFoundError("missing")

    monkeypatch.setattr(queueing, "fetch_job_snapshot", missing)
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/api/v1/indexing-jobs/missing")

    assert response.status_code == 404


def test_sse_stream_emits_progress_and_closes_for_terminal_job(
    tmp_path,
    monkeypatch,
) -> None:
    event = {
        "id": 2,
        "timestamp": "2026-08-08T12:00:00+00:00",
        "status": "succeeded",
        "stage": "completed",
        "message": "Done.",
        "details": {},
    }
    monkeypatch.setattr(
        queueing,
        "fetch_job_snapshot",
        lambda *args: {"status": "succeeded", "events": [event]},
    )
    client = TestClient(create_app(_settings(tmp_path)))

    with client.stream("GET", "/api/v1/indexing-jobs/job-1/events") as response:
        body = "\n".join(response.iter_lines())

    assert response.status_code == 200
    assert "event: progress" in body
    assert "id: 2" in body
    assert '"stage":"completed"' in body


def test_question_uses_existing_rag_pipeline(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "is_indexing_active", lambda settings: False)
    captured = {}

    def fake_answer(question, persist_dir, n_results, **kwargs):
        captured.update(
            question=question,
            persist_dir=persist_dir,
            n_results=n_results,
            **kwargs,
        )
        return RagAnswer(
            question=question,
            answer="Grounded answer",
            citations=[],
            status="ok",
        )

    fake_pipeline = SimpleNamespace(answer_question=fake_answer)
    monkeypatch.setitem(sys.modules, "rag.pipeline", fake_pipeline)
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.post(
        "/api/v1/questions",
        json={
            "question": "What is a VAE?",
            "n_results": 3,
            "use_graph": False,
            "include_trace": True,
            "max_graph_results": 2,
        },
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Grounded answer"
    assert captured["use_graph"] is False
    assert captured["include_trace"] is True
    assert captured["max_graph_results"] == 2


def test_question_is_blocked_during_indexing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "is_indexing_active", lambda settings: True)
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.post(
        "/api/v1/questions",
        json={"question": "What is a VAE?"},
    )

    assert response.status_code == 409
