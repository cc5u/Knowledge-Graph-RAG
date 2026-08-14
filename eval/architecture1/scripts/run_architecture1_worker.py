"""Run the serialized Architecture 1 RQ worker natively on macOS."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise SystemExit(f"{path}:{line_number}: expected KEY=VALUE")
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def native_worker_environment(root: Path) -> dict[str, str]:
    return {
        "PYTHONPATH": str(root),
        "REDIS_URL": "redis://localhost:6380/1",
        "RAG_QUEUE_NAME": "architecture1-indexing",
        "RAG_UPLOAD_DIR": str(root / "uploads" / "architecture1"),
        "RAG_OUTPUT_DIR": str(root / "output" / "architecture1" / "backend"),
        "OLLAMA_HOST": "http://localhost:11434",
        "NEO4J_URI": "bolt://localhost:7688",
        "NEO4J_USERNAME": "neo4j",
    }


def worker_command(rq: str, redis_url: str, queue_name: str) -> list[str]:
    return [
        rq,
        "worker",
        "--url",
        redis_url,
        "--name",
        "architecture1-worker-native",
        "--worker-class",
        "rq.worker.SimpleWorker",
        queue_name,
    ]


def validate_environment(env_file: Path) -> None:
    password = os.environ.get("NEO4J_PASSWORD", "").strip()
    if not password or password in {"changeme", "choose-a-local-password"}:
        raise SystemExit(f"Configure NEO4J_PASSWORD in {env_file}.")
    if "host.docker.internal" in os.environ.get("OLLAMA_HOST", ""):
        raise SystemExit("A native worker must use OLLAMA_HOST=http://localhost:11434.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Architecture 1 native worker.")
    parser.add_argument(
        "--env-file", type=Path, default=ROOT / "backend" / ".env.native"
    )
    args = parser.parse_args()
    if platform.system() != "Darwin":
        raise SystemExit("This native launcher is intended for macOS.")
    _load_env(args.env_file)
    for key, value in native_worker_environment(ROOT).items():
        os.environ.setdefault(key, value)
    validate_environment(args.env_file)
    for key in ("RAG_UPLOAD_DIR", "RAG_OUTPUT_DIR"):
        Path(os.environ[key]).mkdir(parents=True, exist_ok=True)
    rq = shutil.which("rq")
    if rq is None:
        raise SystemExit("Install backend/requirements-macos.txt in ece1508 first.")
    command = worker_command(rq, os.environ["REDIS_URL"], os.environ["RAG_QUEUE_NAME"])
    print(
        f"Starting Architecture 1 native worker queue={os.environ['RAG_QUEUE_NAME']!r} "
        "process_mode='simple-nonforking'",
        flush=True,
    )
    os.execv(rq, command)


if __name__ == "__main__":
    main()
