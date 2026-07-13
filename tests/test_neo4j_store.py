import json

import pytest

from storage.neo4j_store import Neo4jStore, load_extraction_records


class FakeRecord(dict):
    pass


class FakeDriver:
    def __init__(self) -> None:
        self.calls = []

    def execute_query(self, query, **kwargs):
        self.calls.append((query, kwargs))
        if "RETURN documents, chunks, entities" in query:
            return (
                [
                    FakeRecord(
                        documents=1,
                        chunks=1,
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
    assert len(driver.calls) == 6  # three constraints, two upserts, one stats query


def test_fetch_neighborhood_validates_hops() -> None:
    store, _ = _store_with_fake_driver()
    with pytest.raises(ValueError, match="hops"):
        store.fetch_neighborhood(["chunk-1"], hops=3)


def test_fetch_neighborhood_returns_plain_dicts() -> None:
    store, _ = _store_with_fake_driver()
    result = store.fetch_neighborhood(["chunk-1"], hops=1)
    assert result["anchor_entities"][0]["name"] == "VAE"
    assert result["relationships"][0]["relation"] == "USES"
