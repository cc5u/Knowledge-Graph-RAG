from pathlib import Path

from graphdb.queries import get_related_concepts
from vectorstore.pipeline import get_by_concept_ids
from vectorstore.schema import SearchResult


def expand_with_graph(
    results: list[SearchResult], persist_dir: Path, max_extra: int = 5
) -> tuple[list[SearchResult], set[str], str | None]:
    """Returns (combined_results, graph_sourced_concept_ids, expansion_error). Never raises — a
    Neo4j or Chroma failure degrades to (results, set(), "graph expansion failed: ...")."""
    entity_ids = sorted({r.entity_id for r in results if r.entity_id})
    if not entity_ids:
        return results, set(), None

    existing_concept_ids = [r.concept_id for r in results]
    try:
        pairs = get_related_concepts(entity_ids, existing_concept_ids, limit=max_extra)
        if not pairs:
            return results, set(), None
        extra = get_by_concept_ids([concept_id for _, concept_id in pairs], persist_dir)
    except Exception as e:
        return results, set(), f"graph expansion failed: {e}"

    return results + extra, {r.concept_id for r in extra}, None
