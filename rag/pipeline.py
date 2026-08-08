from pathlib import Path

from rag.client import call_generation
from rag.graph_context import expand_with_graph
from rag.parsing import AnswerParseError, parse_answer
from rag.prompts import render_grounding_prompt
from rag.schema import Citation, RagAnswer
from vectorstore.pipeline import search
from vectorstore.schema import SearchResult


def _to_citation(result: SearchResult, via_graph: bool) -> Citation:
    return Citation(
        concept_id=result.concept_id,
        title=result.title,
        source_doc_id=result.source_doc_id,
        source_pages=result.source_pages,
        entity_id=result.entity_id,
        distance=result.distance,
        via_graph=via_graph,
    )


def answer_question(question: str, persist_dir: Path, n_results: int = 5) -> RagAnswer:
    try:
        results = search(question, persist_dir, n_results)
    except Exception as e:
        return RagAnswer(
            question=question, answer="", citations=[], status="error", error=f"retrieval failed: {e}"
        )

    if not results:
        return RagAnswer(
            question=question,
            answer="I don't know — no relevant notes were found for this question.",
            citations=[],
            status="ok",
        )

    combined, graph_concept_ids, expansion_error = expand_with_graph(results, persist_dir)
    citations = [_to_citation(r, via_graph=r.concept_id in graph_concept_ids) for r in combined]

    try:
        raw = call_generation(render_grounding_prompt(question, combined, graph_concept_ids))
    except Exception as e:
        return RagAnswer(
            question=question, answer="", citations=citations, status="error",
            error=f"generation call failed: {e}", graph_expansion_note=expansion_error,
        )

    try:
        parsed = parse_answer(raw)
    except AnswerParseError as e:
        return RagAnswer(
            question=question, answer="", citations=citations, status="error",
            error=str(e), graph_expansion_note=expansion_error,
        )

    return RagAnswer(
        question=question, answer=parsed.answer, citations=citations, status="ok",
        graph_expansion_note=expansion_error,
    )
