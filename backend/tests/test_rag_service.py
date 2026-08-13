from __future__ import annotations

from backend.config import Settings
from backend.models import QuestionRequest
from backend import rag_service


def test_vector_question_returns_evaluation_trace(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        rag_service,
        "answer_question",
        lambda *args, **kwargs: {
            "question": "What is a VAE?",
            "answer": "A variational autoencoder.",
            "retrieval_seconds": 0.1,
            "generation_seconds": 0.2,
            "total_seconds": 0.3,
            "insufficient_evidence": False,
            "citations": [
                {
                    "chunk_id": "chunk-1",
                    "source_file": "lecture.pdf",
                    "pages": [2],
                    "claim": "claim",
                    "valid": True,
                }
            ],
            "retrieval": {
                "settings": {"collection": "a1"},
                "vector_hits": [
                    {
                        "chunk_id": "chunk-1",
                        "text": "context",
                        "source_file": "lecture.pdf",
                        "pages": [2],
                        "rank": 1,
                        "distance": 0.1,
                    }
                ],
                "graph": {"relationships": []},
            },
        },
    )
    settings = Settings(
        project_root=tmp_path,
        output_dir=tmp_path / "output",
        upload_dir=tmp_path / "uploads",
    )
    result = rag_service.ask(
        QuestionRequest(
            question="What is a VAE?", use_graph=False, include_trace=True
        ),
        settings,
    )
    assert result["status"] == "ok"
    assert result["used_source_ids"] == ["chunk-1"]
    assert result["trace"]["vector_contexts"][0]["content"] == "context"
    assert result["trace"]["graph_contexts"] == []
