from embeddings.chroma_store import delete_document_chunks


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
