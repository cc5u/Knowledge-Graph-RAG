from __future__ import annotations

import time
import re
from pathlib import Path
from typing import Any

from ollama import Client
from pydantic import ValidationError

from embeddings.chroma_store import DEFAULT_MODEL
from model_config import ANSWER_OPTIONS, GENERATION_MODEL
from retrieval.hybrid import hybrid_retrieve, vector_retrieve
from storage.neo4j_store import Neo4jStore
from .schema import GroundedAnswer


SYSTEM_PROMPT = """Answer the question using only the supplied retrieved context.
Do not use outside knowledge. Every factual statement must be supported by at least
one citation. In the answer text, cite sources as [source_file, p. N] or
[source_file, pp. N-M]. Also return structured citations using exact chunk IDs,
source filenames, and page numbers from the context. If the context does not
support the answer, say so clearly and set insufficient_evidence to true.
Never invent a page number, chunk ID, relationship, or source.
When the question asks how two concepts are connected, explicitly state the
intermediate entity and each supporting relationship from the graph facts."""

ANSWER_LIMIT = """Keep the answer concise: at most 450 words and at most 8
structured citations. Complete the JSON object before reaching the output limit."""
RETRY_INSTRUCTION = """Your previous response was incomplete or did not match the
required JSON schema. Try again from the same evidence. Return only a complete JSON
object, limit the answer to 300 words, and include at most 6 citations."""


def build_context(
    retrieval: dict[str, Any],
    max_chunks: int = 4,
    max_relationships: int = 16,
    max_characters: int = 9000,
) -> dict[str, Any]:
    parts: list[str] = []
    selected_chunks = []
    selected_relationships = []
    character_count = 0

    for hit in retrieval.get("vector_hits", [])[:max_chunks]:
        header = (
            f"[CHUNK {hit['chunk_id']} | {hit['source_file']} | "
            f"pages {hit['pages']} | section {hit['section_path']}]\n"
        )
        remaining = max_characters - character_count - len(header)
        if remaining <= 0:
            break
        text = str(hit.get("text", ""))[:remaining]
        rendered = header + text
        parts.append(rendered)
        selected_chunks.append({**hit, "text": text})
        character_count += len(rendered)

    for relationship in retrieval.get("graph", {}).get("relationships", [])[
        :max_relationships
    ]:
        rendered = (
            f"[FACT {relationship.get('evidence_chunk_id')} | "
            f"{relationship.get('source_file')} | pages {relationship.get('pages')}]\n"
            f"{relationship.get('source')} --{relationship.get('relation')}--> "
            f"{relationship.get('target')}\n"
            f"Evidence: {relationship.get('evidence', '')}\n"
            f"Rerank score: {relationship.get('rerank_score', 0)}"
        )
        if character_count + len(rendered) > max_characters:
            break
        parts.append(rendered)
        selected_relationships.append(relationship)
        character_count += len(rendered)

    return {
        "text": "\n\n".join(parts),
        "chunks": selected_chunks,
        "relationships": selected_relationships,
        "character_count": character_count,
        "approximate_tokens": max(1, character_count // 4),
    }


def _valid_source_catalog(context: dict[str, Any]) -> dict[str, dict[str, Any]]:
    catalog = {
        chunk["chunk_id"]: {
            "source_file": chunk["source_file"],
            "pages": set(chunk.get("pages", [])),
        }
        for chunk in context["chunks"]
    }
    for relationship in context["relationships"]:
        chunk_id = relationship.get("evidence_chunk_id")
        if chunk_id:
            catalog[chunk_id] = {
                "source_file": relationship.get("source_file"),
                "pages": set(relationship.get("pages") or []),
            }
    return catalog


def validate_citations(
    citations: list[dict[str, Any]],
    context: dict[str, Any],
) -> list[dict[str, Any]]:
    catalog = _valid_source_catalog(context)
    validated = []
    for citation in citations:
        source = catalog.get(citation["chunk_id"])
        pages = set(citation.get("pages", []))
        valid = bool(
            source
            and citation.get("source_file") == source["source_file"]
            and pages
            and pages.issubset(source["pages"])
        )
        validated.append({**citation, "valid": valid})
    return validated


def recover_inline_citations(
    answer: str,
    context: dict[str, Any],
) -> list[dict[str, Any]]:
    """Recover valid structured citations if the model only emitted inline ones."""

    catalog = _valid_source_catalog(context)
    pattern = re.compile(
        r"\[(?:source_file:\s*)?([^,\]]+),\s*(?:pp?\.|pages?)\s*"
        r"(\[[0-9,\s]+\]|\d+(?:\s*-\s*\d+)?)\]",
        flags=re.IGNORECASE,
    )
    recovered = []
    for match in pattern.finditer(answer):
        source_file = match.group(1).strip()
        page_expression = match.group(2)
        numbers = [int(value) for value in re.findall(r"\d+", page_expression)]
        if "-" in page_expression and len(numbers) == 2:
            pages = list(range(numbers[0], numbers[1] + 1))
        else:
            pages = numbers
        if source_file in catalog and set(pages).issubset(catalog[source_file]["pages"]):
            source_file = catalog[source_file]["source_file"]
        if source_file.casefold() == "source_file":
            matching_files = {
                source["source_file"]
                for source in catalog.values()
                if set(pages).issubset(source["pages"])
            }
            if len(matching_files) == 1:
                source_file = next(iter(matching_files))
        for chunk_id, source in catalog.items():
            if (
                source_file == source["source_file"]
                and set(pages).issubset(source["pages"])
            ):
                recovered.append(
                    {
                        "chunk_id": chunk_id,
                        "source_file": source_file,
                        "pages": pages,
                        "claim": answer,
                    }
                )
                break
    return recovered


def generate_grounded_answer(
    question: str,
    retrieval: dict[str, Any],
    model: str = GENERATION_MODEL,
    host: str = "http://localhost:11434",
    max_chunks: int = 4,
    max_relationships: int = 16,
    max_context_characters: int = 9000,
    max_generation_attempts: int = 2,
    client: Any | None = None,
) -> dict[str, Any]:
    if max_generation_attempts < 1:
        raise ValueError("max_generation_attempts must be at least 1")

    context = build_context(
        retrieval,
        max_chunks,
        max_relationships,
        max_context_characters,
    )
    ollama_client = client or Client(host=host)
    started = time.perf_counter()
    messages = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{ANSWER_LIMIT}"},
        {
            "role": "user",
            "content": f"QUESTION:\n{question}\n\nRETRIEVED CONTEXT:\n{context['text']}",
        },
    ]
    parsed = None
    last_error: ValidationError | None = None
    done_reason = None
    attempts = 0
    for attempts in range(1, max_generation_attempts + 1):
        attempt_messages = messages
        if attempts > 1:
            attempt_messages = [
                *messages,
                {"role": "user", "content": RETRY_INSTRUCTION},
            ]
        response = ollama_client.chat(
            model=model,
            messages=attempt_messages,
            format=GroundedAnswer.model_json_schema(),
            think=False,
            options=ANSWER_OPTIONS,
        )
        done_reason = getattr(response, "done_reason", None)
        try:
            parsed = GroundedAnswer.model_validate_json(response.message.content)
            break
        except ValidationError as error:
            last_error = error

    generation_seconds = time.perf_counter() - started
    if parsed is None:
        reason = f" (Ollama done reason: {done_reason})" if done_reason else ""
        raise RuntimeError(
            "Ollama did not return a complete GroundedAnswer JSON object after "
            f"{attempts} attempts{reason}. Try reducing --max-context-characters "
            "or verify that the selected model supports structured output."
        ) from last_error

    raw_citations = [citation.model_dump() for citation in parsed.citations]
    citations_recovered = False
    if not raw_citations and not parsed.insufficient_evidence:
        raw_citations = recover_inline_citations(parsed.answer, context)
        citations_recovered = bool(raw_citations)
    citations = validate_citations(raw_citations, context)
    return {
        "answer": parsed.answer,
        "insufficient_evidence": parsed.insufficient_evidence,
        "citations": citations,
        "citations_recovered_from_answer": citations_recovered,
        "all_citations_valid": bool(citations) and all(
            citation["valid"] for citation in citations
        ),
        "generation_model": model,
        "generation_seconds": round(generation_seconds, 6),
        "generation_attempts": attempts,
        "context": context,
    }


def answer_question(
    question: str,
    mode: str,
    neo4j_store: Neo4jStore | None = None,
    database_path: Path = Path("data/chroma"),
    collection_name: str = "course_materials",
    embedding_model: str = DEFAULT_MODEL,
    answer_model: str = GENERATION_MODEL,
    ollama_host: str = "http://localhost:11434",
    vector_results: int = 5,
    graph_hops: int = 1,
    relationship_limit: int = 50,
    max_chunks: int = 4,
    max_relationships: int = 12,
    max_context_characters: int = 9000,
) -> dict[str, Any]:
    if mode not in {"vector", "hybrid"}:
        raise ValueError("mode must be 'vector' or 'hybrid'")
    if mode == "hybrid" and neo4j_store is None:
        raise ValueError("neo4j_store is required for hybrid mode")

    retrieval_started = time.perf_counter()
    if mode == "hybrid":
        retrieval = hybrid_retrieve(
            question,
            neo4j_store,
            database_path,
            collection_name,
            embedding_model,
            vector_results,
            graph_hops,
            relationship_limit,
        )
    else:
        retrieval = vector_retrieve(
            question,
            database_path,
            collection_name,
            embedding_model,
            vector_results,
        )
    retrieval_seconds = time.perf_counter() - retrieval_started
    generated = generate_grounded_answer(
        question,
        retrieval,
        answer_model,
        ollama_host,
        max_chunks,
        max_relationships if mode == "hybrid" else 0,
        max_context_characters,
    )
    return {
        "question": question,
        "mode": mode,
        "retrieval_seconds": round(retrieval_seconds, 6),
        "total_seconds": round(retrieval_seconds + generated["generation_seconds"], 6),
        "retrieval": retrieval,
        **generated,
    }
