from types import SimpleNamespace

import pytest

from generation.grounded import (
    build_context,
    generate_grounded_answer,
    recover_inline_citations,
    validate_citations,
)


def test_context_budget_and_citation_validation() -> None:
    retrieval = {
        "vector_hits": [
            {
                "chunk_id": "chunk-1",
                "source_file": "lecture.pdf",
                "pages": [2, 3],
                "section_path": ["Course"],
                "text": "The class is held in MP 102.",
            }
        ],
        "graph": {"relationships": []},
    }
    context = build_context(retrieval, max_characters=500)
    citations = validate_citations(
        [
            {
                "chunk_id": "chunk-1",
                "source_file": "lecture.pdf",
                "pages": [3],
                "claim": "The class is in MP 102.",
            },
            {
                "chunk_id": "chunk-1",
                "source_file": "lecture.pdf",
                "pages": [9],
                "claim": "Invalid page.",
            },
        ],
        context,
    )
    assert context["character_count"] <= 500
    assert citations[0]["valid"] is True
    assert citations[1]["valid"] is False

    recovered = recover_inline_citations(
        "The class is in MP 102 [lecture.pdf, p. 3].",
        context,
    )
    assert recovered[0]["chunk_id"] == "chunk-1"
    recovered_pages = recover_inline_citations(
        "Two viewpoints [source_file: lecture.pdf, pages [2, 3]]",
        context,
    )
    assert recovered_pages[0]["pages"] == [2, 3]
    recovered_placeholder = recover_inline_citations(
        "The class is in MP 102 [source_file, p. 3].",
        context,
    )
    assert recovered_placeholder[0]["source_file"] == "lecture.pdf"
    recovered_chunk_label = recover_inline_citations(
        "The class is in MP 102 [chunk-1, p. 3].",
        context,
    )
    assert recovered_chunk_label[0]["source_file"] == "lecture.pdf"


class FakeOllamaClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = iter(responses)
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            message=SimpleNamespace(content=next(self.responses)),
            done_reason="length",
        )


def _retrieval_fixture() -> dict:
    return {
        "vector_hits": [
            {
                "chunk_id": "chunk-1",
                "source_file": "lecture.pdf",
                "pages": [3],
                "section_path": ["Course"],
                "text": "A variational autoencoder contains an encoder and decoder.",
            }
        ],
        "graph": {"relationships": []},
    }


def test_generation_retries_truncated_json() -> None:
    valid = (
        '{"answer":"A VAE has an encoder and decoder [lecture.pdf, p. 3].",'
        '"insufficient_evidence":false,"citations":[{"chunk_id":"chunk-1",'
        '"source_file":"lecture.pdf","pages":[3],"claim":"A VAE has an encoder '
        'and decoder."}]}'
    )
    client = FakeOllamaClient(['{"answer":"truncated', valid])

    result = generate_grounded_answer(
        "What is a VAE?",
        _retrieval_fixture(),
        client=client,
    )

    assert result["generation_attempts"] == 2
    assert result["all_citations_valid"] is True
    assert len(client.calls) == 2
    assert "previous response was incomplete" in client.calls[1]["messages"][-1][
        "content"
    ].lower()
    assert client.calls[0]["options"]["num_predict"] == 2048


def test_generation_reports_persistent_invalid_json() -> None:
    client = FakeOllamaClient(['{"answer":"bad', '{"answer":"still bad'])

    with pytest.raises(RuntimeError, match="after 2 attempts"):
        generate_grounded_answer(
            "What is a VAE?",
            _retrieval_fixture(),
            client=client,
        )
