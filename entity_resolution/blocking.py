from dataclasses import dataclass
from pathlib import Path

from entity_resolution.embeddings import compute_embeddings, cosine_similarity
from entity_resolution.store import get_client, get_collection
from extractor.loader import ParsedNote

# Each note only ever candidates with its TOP_K most-similar other notes, bounding total
# candidates to at most len(notes) * TOP_K regardless of note-set size or similarity distribution.
# MIN_SIMILARITY is a floor below which even a top-K neighbor isn't a real candidate. Both are
# placeholders pending calibration against real embeddings on real extracted content.
TOP_K = 10
MIN_SIMILARITY = 0.5

_MAX_BODY_CHARS = 800


@dataclass(frozen=True)
class CandidatePair:
    concept_id_a: str
    concept_id_b: str


def _truncate(text: str, limit: int = _MAX_BODY_CHARS) -> str:
    stripped = text.strip()
    if len(stripped) <= limit:
        return stripped
    return stripped[:limit].rstrip() + "…"


def _embedding_text(note: ParsedNote) -> str:
    return f"{note.title}\n{' '.join(note.tags)}\n{_truncate(note.body)}"


def _existing_state(collection) -> dict[str, dict]:
    existing = collection.get(include=["metadatas", "embeddings"])
    return {
        concept_id: {"content_hash": metadata.get("content_hash", ""), "embedding": embedding}
        for concept_id, metadata, embedding in zip(
            existing["ids"], existing["metadatas"], existing["embeddings"]
        )
    }


def generate_candidate_pairs(
    notes: list[ParsedNote],
    persist_dir: Path,
    previous_pairs: list[CandidatePair] | None = None,
    embed_fn=None,
) -> list[CandidatePair]:
    if len(notes) < 2:
        return []

    # diff against what's already embedded instead of re-embedding and re-scanning everything:
    # an embedding call and an O(n) top-K scan per note are real cost, so re-paying them for
    # every unchanged note on every run — even when a new note is unrelated to all of them — is
    # waste. Only new/changed notes get embedded and top-K-scanned; pairs among unchanged notes
    # are carried forward from the previous run instead of being rediscovered.
    client = get_client(persist_dir)
    collection = get_collection(client)
    existing = _existing_state(collection)

    current_ids = {n.concept_id for n in notes}
    stale_ids = [concept_id for concept_id in existing if concept_id not in current_ids]
    if stale_ids:
        collection.delete(ids=stale_ids)

    unchanged_ids: set[str] = set()
    changed_or_new: list[ParsedNote] = []
    for note in notes:
        prior = existing.get(note.concept_id)
        if prior is not None and prior["content_hash"] == note.generated_content_hash:
            unchanged_ids.add(note.concept_id)
        else:
            changed_or_new.append(note)

    if changed_or_new:
        texts = [_embedding_text(n) for n in changed_or_new]
        fresh_vectors = compute_embeddings(texts, embed_fn)
        collection.upsert(
            ids=[n.concept_id for n in changed_or_new],
            embeddings=fresh_vectors,
            metadatas=[
                {"content_hash": n.generated_content_hash} for n in changed_or_new
            ],
        )
    else:
        fresh_vectors = []

    vectors: dict[str, list[float]] = {
        concept_id: state["embedding"]
        for concept_id, state in existing.items()
        if concept_id in unchanged_ids
    }
    for note, vector in zip(changed_or_new, fresh_vectors):
        vectors[note.concept_id] = vector

    new_pairs: set[tuple[str, str]] = set()
    for note_i in changed_or_new:
        ranked = sorted(
            (
                (cosine_similarity(vectors[note_i.concept_id], vectors[other_id]), other_id)
                for other_id in vectors
                if other_id != note_i.concept_id
            ),
            reverse=True,
        )
        for sim, other_id in ranked[:TOP_K]:
            if sim >= MIN_SIMILARITY:
                new_pairs.add(tuple(sorted((note_i.concept_id, other_id))))

    carried_pairs = {
        tuple(sorted((p.concept_id_a, p.concept_id_b)))
        for p in (previous_pairs or [])
        if p.concept_id_a in unchanged_ids and p.concept_id_b in unchanged_ids
    }

    return [CandidatePair(a, b) for a, b in sorted(new_pairs | carried_pairs)]
