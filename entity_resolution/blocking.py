from dataclasses import dataclass

from entity_resolution.embeddings import compute_embeddings, cosine_similarity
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


def generate_candidate_pairs(notes: list[ParsedNote], embed_fn=None) -> list[CandidatePair]:
    if len(notes) < 2:
        return []

    texts = [_embedding_text(n) for n in notes]
    vectors = compute_embeddings(texts, embed_fn)

    pairs: set[tuple[str, str]] = set()
    for i, note_i in enumerate(notes):
        ranked = sorted(
            (
                (cosine_similarity(vectors[i], vectors[j]), notes[j].concept_id)
                for j in range(len(notes))
                if j != i
            ),
            reverse=True,
        )
        for sim, other_id in ranked[:TOP_K]:
            if sim >= MIN_SIMILARITY:
                pairs.add(tuple(sorted((note_i.concept_id, other_id))))

    return [CandidatePair(a, b) for a, b in sorted(pairs)]
