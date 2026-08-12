from __future__ import annotations

import json

from evaluation.experiment import id_precision_recall, record_from_answer
from evaluation.score_with_ragas import metric_arguments
from rag import pipeline
from vectorstore.schema import SearchResult


def _result(concept_id: str, distance: float | None) -> SearchResult:
    return SearchResult(
        concept_id=concept_id,
        title=f"Title {concept_id}",
        tags=["test"],
        source_doc_id="doc-1",
        source_pages=[1],
        entity_id=f"entity-{concept_id}",
        distance=distance,
        content=f"Content for {concept_id}",
    )


def test_vector_only_trace_skips_graph_and_filters_used_ids(
    tmp_path, monkeypatch
) -> None:
    vector = _result("vector-1", 0.1)
    monkeypatch.setattr(pipeline, "search", lambda *args: [vector])

    def unexpected_expansion(*args, **kwargs):
        raise AssertionError("graph expansion should be disabled")

    monkeypatch.setattr(pipeline, "expand_with_graph", unexpected_expansion)
    monkeypatch.setattr(
        pipeline,
        "call_generation",
        lambda prompt: json.dumps(
            {
                "answer": "Grounded answer",
                "used_source_ids": ["vector-1", "invented-id", "vector-1"],
            }
        ),
    )

    answer = pipeline.answer_question(
        "Question?", tmp_path, use_graph=False, include_trace=True
    )

    assert answer.status == "ok"
    assert answer.used_source_ids == ["vector-1"]
    assert answer.trace is not None
    assert answer.trace.use_graph is False
    assert [item.concept_id for item in answer.trace.vector_contexts] == ["vector-1"]
    assert answer.trace.graph_contexts == []


def test_hybrid_trace_separates_graph_contexts(tmp_path, monkeypatch) -> None:
    vector = _result("vector-1", 0.1)
    graph = _result("graph-1", None)
    monkeypatch.setattr(pipeline, "search", lambda *args: [vector])
    monkeypatch.setattr(
        pipeline,
        "expand_with_graph",
        lambda results, persist_dir, max_extra: (
            results + [graph],
            {"graph-1"},
            None,
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "call_generation",
        lambda prompt: json.dumps(
            {"answer": "Hybrid answer", "used_source_ids": ["graph-1"]}
        ),
    )

    answer = pipeline.answer_question(
        "Question?",
        tmp_path,
        use_graph=True,
        include_trace=True,
        max_graph_results=3,
    )

    assert answer.used_source_ids == ["graph-1"]
    assert answer.trace is not None
    assert [item.concept_id for item in answer.trace.graph_contexts] == ["graph-1"]
    assert answer.trace.graph_contexts[0].rank == 2


def test_evaluation_record_is_directly_ragas_ready(tmp_path, monkeypatch) -> None:
    vector = _result("vector-1", 0.1)
    monkeypatch.setattr(pipeline, "search", lambda *args: [vector])
    monkeypatch.setattr(
        pipeline,
        "call_generation",
        lambda prompt: json.dumps(
            {"answer": "Answer", "used_source_ids": ["vector-1"]}
        ),
    )
    answer = pipeline.answer_question(
        "Question?", tmp_path, use_graph=False, include_trace=True
    )
    question = {
        "id": "q1",
        "category": "direct",
        "question": "Question?",
        "reference_answer": "Answer",
        "reference_concept_ids": ["vector-1"],
        "answerable": True,
        "grading_notes": [],
    }

    record = record_from_answer(question, "vector", answer)

    assert record["retrieved_context_ids"] == ["vector-1"]
    assert record["id_context_precision"] == 1.0
    assert record["id_context_recall"] == 1.0
    assert set(metric_arguments("faithfulness", record)) == {
        "user_input",
        "response",
        "retrieved_contexts",
    }


def test_id_metrics_are_undefined_without_gold_contexts() -> None:
    assert id_precision_recall(["a"], []) == (None, None)
