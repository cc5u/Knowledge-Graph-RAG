from __future__ import annotations

import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend import queueing
from backend.config import Settings
from backend.main import create_app


def _settings(tmp_path) -> Settings:
    return Settings(
        project_root=tmp_path,
        upload_dir=tmp_path / "uploads",
        output_dir=tmp_path / "output",
        redis_url="redis://test/1",
        neo4j_password="test",
        max_upload_bytes=16,
        sse_poll_seconds=0.001,
    )


def test_openapi_describes_binary_uploads(tmp_path) -> None:
    schema = create_app(_settings(tmp_path)).openapi()
    body = schema["components"]["schemas"][
        "Body_create_indexing_job_api_v1_indexing_jobs_post"
    ]
    assert body["properties"]["files"]["items"] == {
        "type": "string",
        "format": "binary",
    }


def test_upload_enqueues_pdf_and_preserves_clean_name(tmp_path, monkeypatch) -> None:
    captured = {}

    def enqueue(job_id, uploads, settings):
        captured.update(job_id=job_id, uploads=uploads, settings=settings)
        return SimpleNamespace(id=job_id)

    monkeypatch.setattr(queueing, "enqueue_indexing_job", enqueue)
    client = TestClient(create_app(_settings(tmp_path)))
    response = client.post(
        "/api/v1/indexing-jobs",
        files={"files": ("../lecture one.pdf", b"pdf-data", "application/pdf")},
    )
    assert response.status_code == 202
    payload = response.json()
    assert payload["files"] == [{"filename": "lecture_one.pdf", "size_bytes": 8}]
    upload = captured["uploads"][0]
    assert upload["path"] == f"{payload['job_id']}/001-lecture_one.pdf"
    assert (tmp_path / "uploads" / upload["path"]).read_bytes() == b"pdf-data"


def test_upload_rejects_non_pdf(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "enqueue_indexing_job", lambda *args: None)
    client = TestClient(create_app(_settings(tmp_path)))
    response = client.post(
        "/api/v1/indexing-jobs",
        files={"files": ("notes.png", b"image", "image/png")},
    )
    assert response.status_code == 415
    assert not (tmp_path / "uploads").exists()


def test_upload_rejects_duplicate_clean_filenames(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "enqueue_indexing_job", lambda *args: None)
    client = TestClient(create_app(_settings(tmp_path)))
    response = client.post(
        "/api/v1/indexing-jobs",
        files=[
            ("files", ("lecture one.pdf", b"first", "application/pdf")),
            ("files", ("lecture_one.pdf", b"second", "application/pdf")),
        ],
    )
    assert response.status_code == 422
    assert response.json()["detail"]["duplicate_filenames"] == ["lecture_one.pdf"]


def test_question_passes_graph_and_trace_controls(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "is_indexing_active", lambda settings: False)
    captured = {}

    def fake_ask(request, settings):
        captured.update(request=request, settings=settings)
        return {
            "question": request.question,
            "answer": "Grounded",
            "citations": [],
            "used_source_ids": [],
            "status": "ok",
            "error": None,
            "trace": {"use_graph": request.use_graph},
        }

    monkeypatch.setitem(sys.modules, "backend.rag_service", SimpleNamespace(ask=fake_ask))
    client = TestClient(create_app(_settings(tmp_path)))
    response = client.post(
        "/api/v1/questions",
        json={
            "question": "What is a VAE?",
            "n_results": 3,
            "use_graph": False,
            "include_trace": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["trace"]["use_graph"] is False
    assert captured["request"].n_results == 3


def test_question_is_blocked_while_indexing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(queueing, "is_indexing_active", lambda settings: True)
    client = TestClient(create_app(_settings(tmp_path)))
    response = client.post(
        "/api/v1/questions", json={"question": "What is a VAE?"}
    )
    assert response.status_code == 409
