from types import SimpleNamespace

from graph.extraction import (
    _relation_label,
    _validate_endpoints,
    extract_chunk,
)
from graph.naming import entity_id, normalize_entity_name
from graph.schema import Entity, KnowledgeGraphExtraction, Relationship


class RetryClient:
    def __init__(self) -> None:
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        content = (
            '{"entities": ['
            if len(self.calls) == 1
            else '{"entities": [], "relationships": []}'
        )
        return SimpleNamespace(message=SimpleNamespace(content=content))


def test_relation_label_normalization() -> None:
    assert _relation_label("is based on") == "IS_BASED_ON"


def test_entity_ids_normalize_case_and_punctuation() -> None:
    assert normalize_entity_name("  Self-Attention ") == "self attention"
    assert entity_id("Self-Attention") == entity_id("self attention")


def test_invalid_relationship_endpoints_are_removed() -> None:
    extraction = KnowledgeGraphExtraction(
        entities=[Entity(name="Transformer", type="CONCEPT")],
        relationships=[
            Relationship(
                source="Transformer",
                relation="uses",
                target="Missing entity",
                evidence="Transformer uses the missing entity.",
            )
        ],
    )

    validated = _validate_endpoints(extraction)
    assert validated.relationships == []


def test_extract_chunk_retries_invalid_structured_output() -> None:
    client = RetryClient()
    chunk = {
        "id": "chunk-1",
        "document_id": "document-1",
        "parent_note_id": "note-1",
        "source_file": "lecture.pdf",
        "pages": [1],
        "section_path": ["Introduction"],
        "text": "A short source chunk.",
    }

    result = extract_chunk(client, "test-model", chunk)

    assert result["entities"] == []
    assert result["relationships"] == []
    assert len(client.calls) == 2
    assert client.calls[0]["options"]["num_ctx"] == 8192
    assert client.calls[1]["options"]["num_predict"] == 1600
