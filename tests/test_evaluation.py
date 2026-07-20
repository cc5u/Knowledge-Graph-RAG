from evaluation.metrics import (
    answer_token_f1,
    citation_validity,
    required_term_recall,
    retrieval_recall,
    source_id_recall,
)


def test_evaluation_metrics() -> None:
    assert required_term_recall(
        "The viewpoints are computational learning and statistical learning.",
        ["Computational Learning", "Statistical Learning"],
    ) == 1.0
    assert retrieval_recall(
        [{"chunk_id": "chunk-1"}],
        ["chunk-1", "chunk-2"],
    ) == 0.5
    assert source_id_recall({"chunk-1", "chunk-2"}, ["chunk-1", "chunk-2"]) == 1.0
    assert citation_validity([{"valid": True}, {"valid": False}]) == 0.5
    assert answer_token_f1("Ali Bereyhi is the instructor", "Ali Bereyhi") > 0
