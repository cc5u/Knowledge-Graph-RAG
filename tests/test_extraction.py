from graph.extraction import (
    _entity_id,
    _normalized_name,
    _relation_label,
    _validate_endpoints,
)
from graph.schema import Entity, KnowledgeGraphExtraction, Relationship


def test_relation_label_normalization() -> None:
    assert _relation_label("is based on") == "IS_BASED_ON"


def test_entity_ids_normalize_case_and_punctuation() -> None:
    assert _normalized_name("  Self-Attention ") == "self attention"
    assert _entity_id("Self-Attention") == _entity_id("self attention")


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
