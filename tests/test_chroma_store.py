import pytest

from embeddings.chroma_store import delete_document_chunks, get_collection
from embeddings.nomic import (
    EmbeddingSpec,
    document_input,
    embed_documents,
    embed_queries,
    query_input,
)


class FakeCollection:
    def __init__(self) -> None:
        self.ids_by_document = {
            "document-1": ["old-1", "old-2"],
            "document-2": ["keep-1"],
        }
        self.deleted: list[str] = []

    def get(self, *, where, include):
        assert include == []
        return {"ids": list(self.ids_by_document.get(where["document_id"], []))}

    def delete(self, *, ids):
        self.deleted.extend(ids)


def test_delete_document_chunks_removes_only_selected_documents() -> None:
    collection = FakeCollection()

    deleted = delete_document_chunks(
        collection,
        ["document-1", "document-1", "missing-document"],
    )

    assert deleted == 2
    assert collection.deleted == ["old-1", "old-2"]


def test_nomic_uses_asymmetric_retrieval_prefixes() -> None:
    spec = EmbeddingSpec(dimensions=2)
    seen = []

    def fake_embed(texts):
        seen.append(list(texts))
        return [[1.0, 0.0] for _ in texts]

    vectors, inputs = embed_documents(["course note"], spec, fake_embed)
    query_vectors = embed_queries(["course question"], spec, fake_embed)

    assert inputs == ["search_document: course note"]
    assert seen == [
        ["search_document: course note"],
        ["search_query: course question"],
    ]
    assert vectors == query_vectors == [[1.0, 0.0]]
    assert document_input("x", spec) != query_input("x", spec)


def test_embedding_spec_changes_when_retrieval_contract_changes() -> None:
    baseline = EmbeddingSpec()
    assert baseline.fingerprint == EmbeddingSpec().fingerprint
    assert baseline.fingerprint != EmbeddingSpec(document_prefix="doc: ").fingerprint
    assert baseline.fingerprint != EmbeddingSpec(model="different-model").fingerprint


def test_nonempty_collection_rejects_incompatible_embedding_spec(tmp_path) -> None:
    original = EmbeddingSpec()
    collection = get_collection(tmp_path, "course_materials", original)
    collection.add(ids=["chunk-1"], embeddings=[[0.0] * original.dimensions])

    with pytest.raises(ValueError, match="incompatible or legacy"):
        get_collection(
            tmp_path,
            "course_materials",
            EmbeddingSpec(document_prefix="changed: "),
        )
