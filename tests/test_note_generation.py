import json
from types import SimpleNamespace

from notes.generation import (
    generate_note,
    generate_notes,
    load_generated_note_records,
    render_generated_notes,
)
from notes.schema import GeneratedNoteRecord


def _content(segment_id: str) -> dict:
    return {
        "title": "Variational autoencoders",
        "summary": "A VAE learns a latent-variable generative model.",
        "key_points": [
            {
                "text": "The encoder maps observations to latent variables.",
                "segment_ids": [segment_id],
            }
        ],
        "concepts": [
            {
                "name": "Latent variable",
                "explanation": "A hidden representation used by the model.",
                "segment_ids": [segment_id],
            }
        ],
        "equations": [],
        "review_questions": ["What does the encoder produce?"],
    }


class FakeClient:
    def __init__(self, contents: list[dict]) -> None:
        self.contents = list(contents)
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        content = self.contents.pop(0)
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(content))
        )


def _note() -> dict:
    return {
        "id": "note-1",
        "document_id": "document-1",
        "source_file": "lecture.pdf",
        "sequence": 0,
        "title": "VAEs",
        "text": "A VAE uses latent variables.",
        "pages": [4],
        "section_path": ["VAEs"],
        "segment_ids": ["segment-1"],
    }


def _segment() -> dict:
    return {
        "id": "segment-1",
        "document_id": "document-1",
        "parent_note_id": "note-1",
        "source_file": "lecture.pdf",
        "pages": [4],
        "section_path": ["VAEs"],
        "text": "A VAE uses an encoder and latent variables.",
    }


def test_generate_note_retries_unknown_segment_reference() -> None:
    invalid = _content("unknown-segment")
    valid = _content("segment-1")
    client = FakeClient([invalid, valid])

    record = generate_note(client, "qwen-test", _note(), [_segment()])

    assert GeneratedNoteRecord.model_validate(record)
    assert record["parent_note_id"] == "note-1"
    assert record["source_id"].startswith("source_")
    assert record["sequence"] == 0
    assert record["content"]["key_points"][0]["segment_ids"] == [
        "segment-1"
    ]
    assert len(client.calls) == 2
    assert "PARENT SOURCE UNIT" in client.calls[0]["messages"][1]["content"]
    assert client.calls[1]["options"]["num_predict"] == 3200


def test_generate_notes_checkpoints_and_renders_markdown(tmp_path) -> None:
    artifact_path = tmp_path / "lecture.chunks.json"
    output_path = tmp_path / "lecture.generated-notes.jsonl"
    markdown_path = tmp_path / "lecture.generated-notes.md"
    artifact_path.write_text(
        json.dumps({"notes": [_note()], "chunks": [_segment()]}),
        encoding="utf-8",
    )
    client = FakeClient([_content("segment-1")])

    first = generate_notes(
        artifact_path,
        output_path,
        client=client,
    )
    second = generate_notes(
        artifact_path,
        output_path,
        client=FakeClient([]),
    )
    records = load_generated_note_records(output_path)
    render_generated_notes(records, markdown_path)

    assert first["processed_this_run"] == 1
    assert second["processed_this_run"] == 0
    assert len(records) == 1
    assert "Variational autoencoders" in markdown_path.read_text()
    assert "segment-1" in markdown_path.read_text()
