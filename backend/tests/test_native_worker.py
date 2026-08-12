from pathlib import Path

import pytest

from scripts.run_native_worker import (
    native_worker_command,
    native_worker_environment,
    validate_native_worker_environment,
)


def test_native_worker_uses_host_shared_directories() -> None:
    root = Path("/project")

    environment = native_worker_environment(root)

    assert environment["RAG_UPLOAD_DIR"] == "/project/uploads"
    assert environment["RAG_OUTPUT_DIR"] == "/project/output"
    assert environment["INGEST_VLM_BACKEND"] == "granite-docling-mlx"
    assert environment["REDIS_URL"] == "redis://localhost:6379/0"


def test_native_worker_does_not_fork() -> None:
    command = native_worker_command(
        "/venv/bin/rq", "redis://localhost:6379/0", "indexing"
    )

    assert command == [
        "/venv/bin/rq",
        "worker",
        "--url",
        "redis://localhost:6379/0",
        "--name",
        "indexing-worker-mlx",
        "--worker-class",
        "rq.worker.SimpleWorker",
        "indexing",
    ]


def test_native_worker_requires_neo4j_password(monkeypatch) -> None:
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    with pytest.raises(SystemExit, match="NEO4J_PASSWORD is not configured"):
        validate_native_worker_environment(Path("backend/.env.native"))


def test_native_worker_accepts_configured_neo4j_password(monkeypatch) -> None:
    monkeypatch.setenv("NEO4J_PASSWORD", "test-password")
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")

    validate_native_worker_environment(Path("backend/.env.native"))


def test_native_worker_rejects_docker_ollama_host(monkeypatch) -> None:
    monkeypatch.setenv("NEO4J_PASSWORD", "test-password")
    monkeypatch.setenv("OLLAMA_HOST", "http://host.docker.internal:11434")

    with pytest.raises(SystemExit, match="worker runs natively"):
        validate_native_worker_environment(Path("backend/.env.native"))
