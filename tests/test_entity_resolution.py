from graph.entity_resolution import build_alias_map, resolve_records
from graph.naming import entity_id


def _record(entities, relationships=None):
    return {
        "chunk_id": "chunk-1",
        "document_id": "document-1",
        "source_file": "lecture.pdf",
        "entities": entities,
        "relationships": relationships or [],
    }


def test_explicit_alias_rewrites_entities_and_relationship_endpoints() -> None:
    records = [
        _record(
            [
                {
                    "id": "old",
                    "name": "Variational AEs",
                    "normalized_name": "variational aes",
                    "type": "CONCEPT",
                    "description": "",
                },
                {
                    "id": "parent",
                    "name": "Deep Generative Models",
                    "normalized_name": "deep generative models",
                    "type": "CONCEPT",
                    "description": "",
                },
            ],
            [
                {
                    "source": "Deep Generative Models",
                    "source_id": "parent",
                    "relation": "INVOLVES",
                    "target": "Variational AEs",
                    "target_id": "old",
                    "evidence": "The course covers Variational AEs.",
                }
            ],
        )
    ]
    config = [
        {
            "canonical": "Variational Autoencoder",
            "type": "METHOD",
            "aliases": ["VAE", "Variational AEs"],
        }
    ]

    resolved, diagnostics = resolve_records(records, config)
    entity = next(
        item
        for item in resolved[0]["entities"]
        if item["name"] == "Variational Autoencoder"
    )
    assert entity["id"] == entity_id("Variational Autoencoder")
    assert entity["aliases"] == ["Variational AEs"]
    assert resolved[0]["relationships"][0]["target"] == "Variational Autoencoder"
    assert diagnostics["replacements"][
        "Variational AEs -> Variational Autoencoder"
    ] == 1


def test_ambiguous_acronym_is_not_automatically_merged() -> None:
    records = [
        _record(
            [
                {"name": "ABC", "type": "CONCEPT"},
                {"name": "Alpha Beta Concept", "type": "CONCEPT"},
                {"name": "Another Basic Concept", "type": "CONCEPT"},
            ]
        )
    ]
    mapping, diagnostics = build_alias_map(records, [])
    assert "abc" not in mapping
    assert len(diagnostics["ambiguous_acronyms"]["ABC"]) == 2
