from chunker.chunker import chunk_document


def _block(index: int, text: str, block_type: str = "paragraph", level=None):
    return {
        "block_index": index,
        "text": text,
        "type": block_type,
        "heading_level": level,
    }


def test_chunk_document_preserves_provenance_and_sections() -> None:
    parsed = {
        "source_file": "lecture.pdf",
        "page_count": 2,
        "pages": [
            {
                "page_number": 1,
                "blocks": [
                    _block(0, "Introduction", "heading", 1),
                    _block(1, "A short opening paragraph."),
                ],
            },
            {
                "page_number": 2,
                "blocks": [
                    _block(0, "Models", "heading", 1),
                    _block(1, "A model paragraph with useful information."),
                ],
            },
        ],
    }

    result = chunk_document(parsed, maximum_tokens=50, minimum_tokens=1)

    assert result["chunk_count"] == 2
    assert result["chunks"][0]["pages"] == [1]
    assert result["chunks"][1]["section_path"] == ["Models"]
    assert result["chunks"][1]["block_refs"][1] == {
        "page_number": 2,
        "block_index": 1,
        "type": "paragraph",
    }


def test_same_level_heading_replaces_previous_heading() -> None:
    parsed = {
        "source_file": "slides.pdf",
        "pages": [
            {
                "page_number": 1,
                "blocks": [
                    _block(0, "First slide", "heading", 3),
                    _block(1, "Body one."),
                    _block(2, "Second slide", "heading", 3),
                    _block(3, "Body two."),
                ],
            }
        ],
    }

    result = chunk_document(parsed, maximum_tokens=50, minimum_tokens=1)

    assert [chunk["section_path"] for chunk in result["chunks"]] == [
        ["First slide"],
        ["Second slide"],
    ]


def test_chunk_ids_are_deterministic() -> None:
    parsed = {
        "source_file": "lecture.pdf",
        "pages": [
            {"page_number": 1, "blocks": [_block(0, "Stable content.")]}
        ],
    }

    first = chunk_document(parsed)
    second = chunk_document(parsed)
    assert first["chunks"][0]["id"] == second["chunks"][0]["id"]
