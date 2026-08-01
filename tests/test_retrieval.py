from retrieval.hybrid import format_vector_hits


def test_format_vector_hits_decodes_chroma_metadata() -> None:
    result = {
        "ids": [["chunk-1"]],
        "documents": [["A variational autoencoder uses latent variables."]],
        "metadatas": [
            [
                {
                    "document_id": "document-1",
                    "parent_note_id": "note-1",
                    "source_file": "lecture.pdf",
                    "pages": "[4, 5]",
                    "section_path": '["Variational autoencoders"]',
                }
            ]
        ],
        "distances": [[0.125]],
    }

    hits = format_vector_hits(result)
    assert hits[0]["rank"] == 1
    assert hits[0]["parent_note_id"] == "note-1"
    assert hits[0]["pages"] == [4, 5]
    assert hits[0]["section_path"] == ["Variational autoencoders"]


def test_format_vector_hits_handles_empty_result() -> None:
    assert format_vector_hits({"ids": [[]]}) == []
