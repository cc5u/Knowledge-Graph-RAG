import json

import pytest

from storage.neo4j_store import (
    NEXT_NOTE_QUERY,
    NOTE_INSERT_QUERY,
    Neo4jStore,
    load_extraction_records,
)


class FakeRecord(dict):
    pass


class FakeDriver:
    def __init__(self) -> None:
        self.calls = []

    def execute_query(self, query, **kwargs):
        self.calls.append((query, kwargs))
        if "RETURN data_sources, documents, notes" in query:
            return (
                [
                    FakeRecord(
                        data_sources=1,
                        documents=1,
                        notes=1,
                        retrieval_segments=1,
                        entities=2,
                        relationships=1,
                    )
                ],
                None,
                None,
            )
        if "chunk.id AS chunk_id" in query:
            return (
                [FakeRecord(chunk_id="chunk-1", id="entity-1", name="VAE")],
                None,
                None,
            )
        if "MATCH path" in query:
            return (
                [
                    FakeRecord(
                        source="VAE",
                        relation="USES",
                        target="Latent variable",
                    )
                ],
                None,
                None,
            )
        return [], None, None


def _store_with_fake_driver() -> tuple[Neo4jStore, FakeDriver]:
    store = object.__new__(Neo4jStore)
    driver = FakeDriver()
    store.driver = driver
    store.database = "neo4j"
    return store, driver


def test_load_extraction_records(tmp_path) -> None:
    path = tmp_path / "knowledge.jsonl"
    record = {
        "chunk_id": "chunk-1",
        "document_id": "document-1",
        "source_file": "lecture.pdf",
        "entities": [],
        "relationships": [],
    }
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    assert load_extraction_records(path) == [record]


def test_load_extraction_records_rejects_missing_fields(tmp_path) -> None:
    path = tmp_path / "knowledge.jsonl"
    path.write_text('{"chunk_id": "chunk-1"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Missing fields"):
        load_extraction_records(path)


def test_insert_records_is_batched_and_returns_stats() -> None:
    store, driver = _store_with_fake_driver()
    record = {
        "chunk_id": "chunk-1",
        "document_id": "document-1",
        "source_file": "lecture.pdf",
        "entities": [],
        "relationships": [],
    }
    stats = store.insert_records([record], batch_size=1)

    assert stats["entities"] == 2
    assert len(driver.calls) == 9  # six constraints, two upserts, one stats query


def test_insert_generated_notes_builds_note_segment_and_next_edges() -> None:
    store, driver = _store_with_fake_driver()
    base = {
        "schema_version": 1,
        "source_id": "source-1",
        "document_id": "document-1",
        "source_file": "lecture.pdf",
        "pages": [1],
        "section_path": ["Topic"],
        "segment_ids": ["segment-1"],
        "source_content_hash": "a" * 64,
        "model": "qwen-test",
        "content": {
            "title": "Topic",
            "summary": "Summary",
            "key_points": [],
            "concepts": [],
            "equations": [],
            "review_questions": [],
        },
    }
    records = [
        {
            **base,
            "id": "generated-note-1",
            "parent_note_id": "parent-1",
            "sequence": 0,
        },
        {
            **base,
            "id": "generated-note-2",
            "parent_note_id": "parent-2",
            "sequence": 1,
            "segment_ids": ["segment-2"],
        },
    ]

    stats = store.insert_generated_notes(records)

    queries = [query for query, _ in driver.calls]
    assert stats["notes"] == 1
    assert NOTE_INSERT_QUERY in queries
    assert NEXT_NOTE_QUERY in queries


def test_fetch_neighborhood_validates_hops() -> None:
    store, _ = _store_with_fake_driver()
    with pytest.raises(ValueError, match="hops"):
        store.fetch_neighborhood(["chunk-1"], hops=3)


def test_fetch_neighborhood_returns_plain_dicts() -> None:
    store, _ = _store_with_fake_driver()
    result = store.fetch_neighborhood(["chunk-1"], hops=1)
    assert result["anchor_entities"][0]["name"] == "VAE"
    assert result["relationships"][0]["relation"] == "USES"
