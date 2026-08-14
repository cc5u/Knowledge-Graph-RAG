import json
from pathlib import Path
from types import SimpleNamespace

from eval.ragas.scripts import run_experiment
from eval.ragas.scripts.score_with_ragas import metric_arguments


def test_load_questions_and_id_metrics(tmp_path: Path) -> None:
    questions = tmp_path / "questions.jsonl"
    questions.write_text(
        json.dumps(
            {
                "id": "q1",
                "category": "fact",
                "question": "Question?",
                "reference_answer": "Answer.",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    loaded = run_experiment.load_questions(questions)

    assert loaded[0]["reference_concept_ids"] == []
    assert loaded[0]["answerable"] is True
    assert run_experiment.id_precision_recall(["a", "b"], ["b", "c"]) == (
        0.5,
        0.5,
    )


def test_hybrid_trace_without_changing_production_pipeline(monkeypatch) -> None:
    vector = SimpleNamespace(
        concept_id="vector-1",
        title="Vector",
        content="Vector context",
        source_doc_id="doc-1",
        source_pages=[1],
        entity_id="entity-1",
        distance=0.1,
    )
    graph = SimpleNamespace(
        concept_id="graph-1",
        title="Graph",
        content="Graph context",
        source_doc_id="doc-1",
        source_pages=[2],
        entity_id="entity-2",
        distance=None,
    )

    class FakeParseError(Exception):
        pass

    components = (
        lambda prompt: json.dumps({"answer": "Grounded answer"}),
        lambda results, persist_dir, max_extra: (
            results + [graph],
            {graph.concept_id},
            None,
        ),
        FakeParseError,
        lambda raw: SimpleNamespace(answer=json.loads(raw)["answer"]),
        lambda question, contexts, graph_ids: "prompt",
        lambda question, persist_dir, n_results: [vector],
    )
    monkeypatch.setattr(run_experiment, "_pipeline_components", lambda: components)

    record = run_experiment.run_variant(
        {
            "id": "q1",
            "category": "fact",
            "question": "Question?",
            "reference_answer": "Grounded answer",
            "reference_concept_ids": ["vector-1", "graph-1"],
            "reference_pages": [1, 2],
            "answerable": True,
            "grading_notes": [],
        },
        "hybrid",
        Path("unused"),
        n_results=5,
        max_graph_results=5,
    )

    assert record["status"] == "ok"
    assert record["response"] == "Grounded answer"
    assert record["vector_context_ids"] == ["vector-1"]
    assert record["graph_context_ids"] == ["graph-1"]
    assert record["id_context_precision"] == 1.0
    assert record["id_context_recall"] == 1.0


def test_ragas_metric_field_selection() -> None:
    record = {
        "user_input": "Question?",
        "response": "Answer.",
        "reference": "Reference.",
        "retrieved_contexts": ["Context."],
    }

    assert set(metric_arguments("faithfulness", record)) == {
        "user_input",
        "response",
        "retrieved_contexts",
    }
