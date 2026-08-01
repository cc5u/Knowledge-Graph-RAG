from copy import deepcopy

from chunker.docling_chunker import _build_note_units


def _segment(sequence: int, section: str, text: str) -> dict:
    return {
        "id": f"segment-{sequence}",
        "document_id": "document-1",
        "parent_note_id": None,
        "source_file": "lecture.pdf",
        "sequence": sequence,
        "text": f"{section}\n{text}",
        "raw_text": text,
        "token_count": len(text.split()),
        "character_count": len(text),
        "pages": [sequence + 1],
        "section_path": [section],
        "element_refs": [
            {
                "element_id": f"#/texts/{sequence}",
                "type": "paragraph",
                "pages": [sequence + 1],
            }
        ],
        "block_refs": [],
    }


def _count_tokens(text: str) -> int:
    return len(text.split())


def test_note_units_group_consecutive_segments_in_the_same_section() -> None:
    segments = [
        _segment(0, "VAEs", "First explanation."),
        _segment(1, "VAEs", "Second explanation."),
        _segment(2, "GANs", "A different topic."),
    ]

    notes = _build_note_units(segments, 100, _count_tokens)

    assert len(notes) == 2
    assert notes[0]["title"] == "VAEs"
    assert notes[0]["segment_ids"] == ["segment-0", "segment-1"]
    assert notes[0]["pages"] == [1, 2]
    assert segments[0]["parent_note_id"] == notes[0]["id"]
    assert segments[2]["parent_note_id"] == notes[1]["id"]


def test_note_units_respect_parent_token_limit_and_are_deterministic() -> None:
    original = [
        _segment(0, "Diffusion", "one two three four"),
        _segment(1, "Diffusion", "five six seven eight"),
    ]
    first_segments = deepcopy(original)
    second_segments = deepcopy(original)

    first = _build_note_units(first_segments, 6, _count_tokens)
    second = _build_note_units(second_segments, 6, _count_tokens)

    assert len(first) == 2
    assert [note["id"] for note in first] == [
        note["id"]
        for note in second
    ]
