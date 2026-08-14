from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from embeddings.chroma_store import DEFAULT_MODEL
from model_config import GENERATION_MODEL


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _origins(value: str | None) -> tuple[str, ...]:
    if not value:
        return ("http://localhost:3000", "http://localhost:5173")
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    upload_dir: Path = PROJECT_ROOT / "uploads" / "architecture1"
    output_dir: Path = PROJECT_ROOT / "output" / "architecture1" / "backend"
    redis_url: str = "redis://localhost:6379/1"
    queue_name: str = "architecture1-indexing"
    collection_name: str = "architecture1_course_materials"
    embedding_model: str = DEFAULT_MODEL
    generation_model: str = GENERATION_MODEL
    ollama_host: str = "http://localhost:11434"
    neo4j_uri: str = "bolt://localhost:7688"
    neo4j_username: str = "neo4j"
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    docling_pipeline: str = "standard"
    docling_device: str = "auto"
    docling_vlm_engine: str = "auto"
    docling_vlm_preset: str = "granite_docling"
    docling_threads: int = 4
    maximum_tokens: int = 350
    minimum_tokens: int = 100
    parent_max_tokens: int = 1200
    generate_notes: bool = True
    max_files_per_job: int = 12
    max_upload_bytes: int = 50 * 1024 * 1024
    job_timeout_seconds: int = 8 * 60 * 60
    result_ttl_seconds: int = 7 * 24 * 60 * 60
    failure_ttl_seconds: int = 7 * 24 * 60 * 60
    sse_poll_seconds: float = 1.0
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: ("http://localhost:3000", "http://localhost:5173")
    )

    @property
    def parsed_dir(self) -> Path:
        return self.output_dir / "parsed"

    @property
    def chunks_dir(self) -> Path:
        return self.output_dir / "chunks"

    @property
    def notes_dir(self) -> Path:
        return self.output_dir / "notes"

    @property
    def extraction_dir(self) -> Path:
        return self.output_dir / "extraction"

    @property
    def resolved_path(self) -> Path:
        return self.output_dir / "resolved" / "corpus.resolved.jsonl"

    @property
    def vectorstore_dir(self) -> Path:
        return self.output_dir / "chroma"

    @classmethod
    def from_env(cls) -> "Settings":
        root = Path(os.environ.get("RAG_PROJECT_ROOT", PROJECT_ROOT)).resolve()
        output = Path(
            os.environ.get(
                "RAG_OUTPUT_DIR", root / "output" / "architecture1" / "backend"
            )
        ).resolve()
        return cls(
            project_root=root,
            upload_dir=Path(
                os.environ.get("RAG_UPLOAD_DIR", root / "uploads" / "architecture1")
            ).resolve(),
            output_dir=output,
            redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379/1"),
            queue_name=os.environ.get("RAG_QUEUE_NAME", "architecture1-indexing"),
            collection_name=os.environ.get(
                "RAG_COLLECTION", "architecture1_course_materials"
            ),
            embedding_model=os.environ.get("RAG_EMBEDDING_MODEL", DEFAULT_MODEL),
            generation_model=os.environ.get("RAG_GENERATION_MODEL", GENERATION_MODEL),
            ollama_host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
            neo4j_uri=os.environ.get("NEO4J_URI", "bolt://localhost:7688"),
            neo4j_username=os.environ.get(
                "NEO4J_USERNAME", os.environ.get("NEO4J_USER", "neo4j")
            ),
            neo4j_password=os.environ.get("NEO4J_PASSWORD", ""),
            neo4j_database=os.environ.get("NEO4J_DATABASE", "neo4j"),
            docling_pipeline=os.environ.get("RAG_DOCLING_PIPELINE", "standard"),
            docling_device=os.environ.get("RAG_DOCLING_DEVICE", "auto"),
            docling_vlm_engine=os.environ.get("RAG_DOCLING_VLM_ENGINE", "auto"),
            docling_vlm_preset=os.environ.get(
                "RAG_DOCLING_VLM_PRESET", "granite_docling"
            ),
            docling_threads=int(os.environ.get("RAG_DOCLING_THREADS", "4")),
            maximum_tokens=int(os.environ.get("RAG_MAXIMUM_TOKENS", "350")),
            minimum_tokens=int(os.environ.get("RAG_MINIMUM_TOKENS", "100")),
            parent_max_tokens=int(os.environ.get("RAG_PARENT_MAX_TOKENS", "1200")),
            generate_notes=os.environ.get("RAG_GENERATE_NOTES", "true").lower()
            not in {"0", "false", "no"},
            max_files_per_job=int(os.environ.get("RAG_MAX_FILES", "12")),
            max_upload_bytes=int(
                os.environ.get("RAG_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))
            ),
            job_timeout_seconds=int(
                os.environ.get("RAG_JOB_TIMEOUT_SECONDS", str(8 * 60 * 60))
            ),
            result_ttl_seconds=int(
                os.environ.get("RAG_RESULT_TTL_SECONDS", str(7 * 24 * 60 * 60))
            ),
            failure_ttl_seconds=int(
                os.environ.get("RAG_FAILURE_TTL_SECONDS", str(7 * 24 * 60 * 60))
            ),
            sse_poll_seconds=float(os.environ.get("RAG_SSE_POLL_SECONDS", "1")),
            allowed_origins=_origins(os.environ.get("RAG_ALLOWED_ORIGINS")),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
