from pathlib import Path

import pytest

from scripts.run_architecture1_worker import (
    native_worker_environment,
    validate_environment,
    worker_command,
)


def test_native_worker_has_isolated_paths_and_queue() -> None:
    env = native_worker_environment(Path("/project"))
    assert env["RAG_UPLOAD_DIR"] == "/project/uploads/architecture1"
    assert env["RAG_OUTPUT_DIR"] == "/project/output/architecture1/backend"
    assert env["RAG_QUEUE_NAME"] == "architecture1-indexing"


def test_native_worker_is_nonforking() -> None:
    assert worker_command("/env/rq", "redis://localhost:6380/1", "a1") == [
        "/env/rq",
        "worker",
        "--url",
        "redis://localhost:6380/1",
        "--name",
        "architecture1-worker-native",
        "--worker-class",
        "rq.worker.SimpleWorker",
        "a1",
    ]


def test_native_worker_requires_password(monkeypatch) -> None:
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    with pytest.raises(SystemExit, match="Configure NEO4J_PASSWORD"):
        validate_environment(Path("backend/.env.native"))
