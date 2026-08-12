from pathlib import Path
from time import perf_counter

from rag.client import call_generation
from rag.graph_context import expand_with_graph
from rag.parsing import AnswerParseError, parse_answer
from rag.prompts import render_grounding_prompt
from rag.schema import Citation, RagAnswer, RagTiming, RagTrace, RetrievedContext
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


def _to_context(result: SearchResult, rank: int, via_graph: bool) -> RetrievedContext:
    return RetrievedContext(
        concept_id=result.concept_id,
        title=result.title,
        content=result.content,
        source_doc_id=result.source_doc_id,
        source_pages=result.source_pages,
        entity_id=result.entity_id,
        distance=result.distance,
        rank=rank,
        via_graph=via_graph,
    )


def _trace(
    include_trace: bool,
    use_graph: bool,
    vector_results: list[SearchResult],
    graph_results: list[SearchResult],
    retrieval_seconds: float,
    graph_seconds: float,
    generation_seconds: float,
    started_at: float,
) -> RagTrace | None:
    if not include_trace:
        return None
    vector_contexts = [
        _to_context(result, rank, via_graph=False)
        for rank, result in enumerate(vector_results, 1)
    ]
    graph_contexts = [
        _to_context(result, len(vector_results) + rank, via_graph=True)
        for rank, result in enumerate(graph_results, 1)
    ]
    return RagTrace(
        use_graph=use_graph,
        vector_contexts=vector_contexts,
        graph_contexts=graph_contexts,
        timing=RagTiming(
            retrieval_seconds=retrieval_seconds,
            graph_seconds=graph_seconds,
            generation_seconds=generation_seconds,
            total_seconds=perf_counter() - started_at,
        ),
    )


def answer_question(
    question: str,
    persist_dir: Path,
    n_results: int = 5,
    use_graph: bool = True,
    include_trace: bool = False,
    max_graph_results: int = 5,
) -> RagAnswer:
    started_at = perf_counter()
    retrieval_started_at = perf_counter()
    try:
        results = search(question, persist_dir, n_results)
    except Exception as e:
        return RagAnswer(
            question=question,
            answer="",
            citations=[],
            status="error",
            error=f"retrieval failed: {e}",
            trace=_trace(
                include_trace,
                use_graph,
                [],
                [],
                perf_counter() - retrieval_started_at,
                0.0,
                0.0,
                started_at,
            ),
        )
    retrieval_seconds = perf_counter() - retrieval_started_at

    if not results:
        return RagAnswer(
            question=question,
            answer="I don't know — no relevant notes were found for this question.",
            citations=[],
            status="ok",
            trace=_trace(
                include_trace,
                use_graph,
                [],
                [],
                retrieval_seconds,
                0.0,
                0.0,
                started_at,
            ),
        )

    graph_started_at = perf_counter()
    if use_graph:
        combined, graph_concept_ids, expansion_error = expand_with_graph(
            results,
            persist_dir,
            max_extra=max_graph_results,
        )
    else:
        combined, graph_concept_ids, expansion_error = results, set(), None
    graph_seconds = perf_counter() - graph_started_at
    graph_results = [
        result for result in combined if result.concept_id in graph_concept_ids
    ]
    citations = [
        _to_citation(r, via_graph=r.concept_id in graph_concept_ids) for r in combined
    ]

    generation_started_at = perf_counter()
    try:
        raw = call_generation(
            render_grounding_prompt(question, combined, graph_concept_ids)
        )
    except Exception as e:
        generation_seconds = perf_counter() - generation_started_at
        return RagAnswer(
            question=question,
            answer="",
            citations=citations,
            status="error",
            error=f"generation call failed: {e}",
            graph_expansion_note=expansion_error,
            trace=_trace(
                include_trace,
                use_graph,
                results,
                graph_results,
                retrieval_seconds,
                graph_seconds,
                generation_seconds,
                started_at,
            ),
        )

    try:
        parsed = parse_answer(raw)
    except AnswerParseError as e:
        generation_seconds = perf_counter() - generation_started_at
        return RagAnswer(
            question=question,
            answer="",
            citations=citations,
            status="error",
            error=str(e),
            graph_expansion_note=expansion_error,
            trace=_trace(
                include_trace,
                use_graph,
                results,
                graph_results,
                retrieval_seconds,
                graph_seconds,
                generation_seconds,
                started_at,
            ),
        )

    generation_seconds = perf_counter() - generation_started_at
    available_ids = {result.concept_id for result in combined}
    used_source_ids = list(
        dict.fromkeys(
            source_id
            for source_id in parsed.used_source_ids
            if source_id in available_ids
        )
    )
    return RagAnswer(
        question=question,
        answer=parsed.answer,
        citations=citations,
        used_source_ids=used_source_ids,
        status="ok",
        graph_expansion_note=expansion_error,
        trace=_trace(
            include_trace,
            use_graph,
            results,
            graph_results,
            retrieval_seconds,
            graph_seconds,
            generation_seconds,
            started_at,
        ),
    )
