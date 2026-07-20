from graph.extraction import (
    _relation_label,
    _validate_endpoints,
)
from graph.naming import entity_id, normalize_entity_name
from graph.schema import Entity, KnowledgeGraphExtraction, Relationship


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
