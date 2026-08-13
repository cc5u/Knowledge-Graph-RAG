from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# 8443 is the Vite dev server the front_end/ app serves from.
_DEFAULT_ORIGINS = (
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:8443",
)


def _origins_from_env(value: str | None) -> tuple[str, ...]:
    if not value:
        return _DEFAULT_ORIGINS
    return tuple(origin.strip() for origin in value.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    upload_dir: Path = PROJECT_ROOT / "uploads"
    output_dir: Path = PROJECT_ROOT / "output"
    redis_url: str = "redis://localhost:6379/0"
    queue_name: str = "indexing"
    max_files_per_job: int = 10
    max_upload_bytes: int = 50 * 1024 * 1024
    job_timeout_seconds: int = 4 * 60 * 60
    result_ttl_seconds: int = 7 * 24 * 60 * 60
    failure_ttl_seconds: int = 7 * 24 * 60 * 60
    sse_poll_seconds: float = 1.0
    allowed_origins: tuple[str, ...] = field(default_factory=lambda: _DEFAULT_ORIGINS)

    @property
    def ingest_dir(self) -> Path:
        return self.output_dir / "ingest"

    @property
    def extractor_dir(self) -> Path:
        return self.output_dir / "extractor"

    @property
    def entity_resolution_dir(self) -> Path:
        return self.output_dir / "entity_resolution"

    @property
    def entity_resolution_manifest(self) -> Path:
        return self.entity_resolution_dir / "resolved_entities.json"

    @property
    def vectorstore_dir(self) -> Path:
        return self.output_dir / "vectorstore" / "chroma"

    @classmethod
    def from_env(cls) -> Settings:
        project_root = Path(os.environ.get("RAG_PROJECT_ROOT", PROJECT_ROOT)).resolve()
        return cls(
            project_root=project_root,
            upload_dir=Path(
                os.environ.get("RAG_UPLOAD_DIR", project_root / "uploads")
            ).resolve(),
            output_dir=Path(
                os.environ.get("RAG_OUTPUT_DIR", project_root / "output")
            ).resolve(),
            redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
            queue_name=os.environ.get("RAG_QUEUE_NAME", "indexing"),
            max_files_per_job=int(os.environ.get("RAG_MAX_FILES", "10")),
            max_upload_bytes=int(
                os.environ.get("RAG_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))
            ),
            job_timeout_seconds=int(
                os.environ.get("RAG_JOB_TIMEOUT_SECONDS", str(4 * 60 * 60))
            ),
            result_ttl_seconds=int(
                os.environ.get("RAG_RESULT_TTL_SECONDS", str(7 * 24 * 60 * 60))
            ),
            failure_ttl_seconds=int(
                os.environ.get("RAG_FAILURE_TTL_SECONDS", str(7 * 24 * 60 * 60))
            ),
            sse_poll_seconds=float(os.environ.get("RAG_SSE_POLL_SECONDS", "1")),
            allowed_origins=_origins_from_env(os.environ.get("RAG_ALLOWED_ORIGINS")),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
