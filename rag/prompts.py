from vectorstore.schema import SearchResult


def render_grounding_prompt(
    question: str,
    results: list[SearchResult],
    graph_concept_ids: frozenset[str] = frozenset(),
) -> str:
    sources = "\n\n".join(
        f"[Source {i + 1}]"
        f"{', found via the knowledge graph' if r.concept_id in graph_concept_ids else ''}"
        f" (concept_id={r.concept_id}, title={r.title!r}, tags={r.tags})\n{r.content}"
        for i, r in enumerate(results)
    )
    return (
        "You are answering a question using ONLY the source notes below, drawn from a personal "
        "knowledge base. Do not use outside knowledge. If the sources do not contain enough "
        "information to answer confidently, say so explicitly rather than guessing. Return the "
        "exact concept_id of every source actually used in used_source_ids; do not list sources "
        "that were merely available.\n\n"
        f"Sources:\n{sources}\n\n"
        f"Question: {question}\n\n"
        "Respond with a clear, direct answer and the used_source_ids array."
    )
