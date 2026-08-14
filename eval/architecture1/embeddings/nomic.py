from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from typing import Callable, Sequence


DEFAULT_MODEL = os.environ.get("RAG_EMBEDDING_MODEL", "nomic-embed-text:latest")


@dataclass(frozen=True)
class EmbeddingSpec:
    """Versioned contract for every vector stored in an Architecture1 collection."""

    provider: str = "ollama"
    model: str = DEFAULT_MODEL
    model_digest: str = ""
    dimensions: int = 768
    document_prefix: str = "search_document: "
    query_prefix: str = "search_query: "
    input_template: str = "chunk_text"
    template_version: int = 1
    truncate: bool = False
    distance: str = "cosine"

    def canonical_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()


def document_input(text: str, spec: EmbeddingSpec) -> str:
    return f"{spec.document_prefix}{text}"


def query_input(text: str, spec: EmbeddingSpec) -> str:
    return f"{spec.query_prefix}{text}"


def input_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def resolve_embedding_spec(model: str = DEFAULT_MODEL) -> EmbeddingSpec:
    """Resolve a mutable Ollama tag to a content digest for cache provenance."""

    import ollama

    requested = model if ":" in model else f"{model}:latest"
    for installed in ollama.list().models:
        if installed.model == requested:
            return EmbeddingSpec(model=requested, model_digest=installed.digest or "")
    raise RuntimeError(
        f"Ollama embedding model {requested!r} is not installed; run "
        f"`ollama pull {requested}` first"
    )


def _embed(
    texts: Sequence[str],
    spec: EmbeddingSpec,
    embed_fn: Callable[[Sequence[str]], Sequence[Sequence[float]]] | None = None,
) -> list[list[float]]:
    if embed_fn is not None:
        vectors = embed_fn(texts)
    else:
        import ollama

        vectors = ollama.embed(
            model=spec.model,
            input=list(texts),
            truncate=spec.truncate,
            dimensions=spec.dimensions,
        ).embeddings
    rendered = [list(vector) for vector in vectors]
    if len(rendered) != len(texts):
        raise ValueError(
            f"Embedding provider returned {len(rendered)} vectors for {len(texts)} inputs"
        )
    invalid = [len(vector) for vector in rendered if len(vector) != spec.dimensions]
    if invalid:
        raise ValueError(
            f"Embedding dimension mismatch: expected {spec.dimensions}, got {invalid[0]}"
        )
    return rendered


def embed_documents(
    texts: Sequence[str],
    spec: EmbeddingSpec,
    embed_fn: Callable[[Sequence[str]], Sequence[Sequence[float]]] | None = None,
) -> tuple[list[list[float]], list[str]]:
    inputs = [document_input(text, spec) for text in texts]
    return _embed(inputs, spec, embed_fn), inputs


def embed_queries(
    texts: Sequence[str],
    spec: EmbeddingSpec,
    embed_fn: Callable[[Sequence[str]], Sequence[Sequence[float]]] | None = None,
) -> list[list[float]]:
    inputs = [query_input(text, spec) for text in texts]
    return _embed(inputs, spec, embed_fn)
