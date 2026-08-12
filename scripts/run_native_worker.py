"""Launch the RQ indexing worker natively on Apple Silicon with Granite-Docling MLX."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise SystemExit(f"{path}:{line_number}: expected KEY=VALUE")
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def native_worker_environment(project_root: Path) -> dict[str, str]:
    return {
        "PYTHONPATH": str(project_root),
        "REDIS_URL": "redis://localhost:6379/0",
        "RAG_QUEUE_NAME": "indexing",
        "RAG_UPLOAD_DIR": str(project_root / "uploads"),
        "RAG_OUTPUT_DIR": str(project_root / "output"),
        "OLLAMA_HOST": "http://localhost:11434",
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USER": "neo4j",
        "INGEST_VLM_BACKEND": "granite-docling-mlx",
    }


def validate_native_worker_environment(env_file: Path) -> None:
    password = os.environ.get("NEO4J_PASSWORD", "").strip()
    if not password or password in {"changeme", "choose-a-local-password"}:
        raise SystemExit(
            "NEO4J_PASSWORD is not configured for the native worker. Copy "
            "backend/.env.native.example to backend/.env.native and set the same password "
            "used by backend/.env "
            f"(expected native environment file: {env_file})."
        )
    ollama_host = os.environ.get("OLLAMA_HOST", "").strip()
    if "host.docker.internal" in ollama_host:
        raise SystemExit(
            "OLLAMA_HOST points to Docker's host alias, but this worker runs natively. "
            "Set OLLAMA_HOST=http://localhost:11434 in "
            f"{env_file}."
        )


def native_worker_command(
    rq_command: str, redis_url: str, queue_name: str
) -> list[str]:
    return [
        rq_command,
        "worker",
        "--url",
        redis_url,
        "--name",
        "indexing-worker-mlx",
        # RQ's default Worker uses fork(), which is unsafe with macOS Objective-C/Metal.
        # RQ 2.10's SpawnWorker also cannot serialize redis-py 8's HImportRegistry, so this
        # intentionally single local worker executes jobs in-process without either mechanism.
        "--worker-class",
        "rq.worker.SimpleWorker",
        queue_name,
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Architecture2 indexing worker natively with Docling MLX."
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / "backend" / ".env.native",
    )
    args = parser.parse_args()

    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise SystemExit("The native MLX worker requires Apple Silicon macOS.")

    _load_env_file(args.env_file)
    for key, value in native_worker_environment(ROOT).items():
        os.environ.setdefault(key, value)
    validate_native_worker_environment(args.env_file)

    for path_key in ("RAG_UPLOAD_DIR", "RAG_OUTPUT_DIR"):
        Path(os.environ[path_key]).mkdir(parents=True, exist_ok=True)

    rq_command = shutil.which("rq")
    if rq_command is None:
        raise SystemExit(
            "rq is not installed; activate the native environment and install "
            "backend/requirements-macos.txt"
        )

    queue_name = os.environ["RAG_QUEUE_NAME"]
    redis_url = os.environ["REDIS_URL"]
    print(
        f"Starting native MLX worker queue={queue_name!r} redis={redis_url!r} "
        f"output={os.environ['RAG_OUTPUT_DIR']!r} process_mode='simple-nonforking'",
        flush=True,
    )
    os.execv(rq_command, native_worker_command(rq_command, redis_url, queue_name))


if __name__ == "__main__":
    main()
