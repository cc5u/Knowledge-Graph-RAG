from evaluation.architecture1_prepare import convert_ingest_manifest
from evaluation.architecture1_retrieval import provenance_metrics


def test_convert_shared_ingest_blocks_to_architecture1_pages(tmp_path) -> None:
    pdf = tmp_path / "lecture.pdf"
    pdf.write_bytes(b"pdf")
    import hashlib

    content_hash = hashlib.sha256(b"pdf").hexdigest()
    manifest = {
        "content_hash": content_hash,
        "page_count": 2,
        "blocks": [
            {
                "kind": "text",
                "page_number": 2,
                "label": "section_header",
                "text": "VAEs",
            },
            {
                "kind": "text",
                "page_number": 2,
                "label": "text",
                "text": "A VAE has an encoder and decoder.",
            },
            {"kind": "image", "page_number": 2, "text": ""},
        ],
    }

    converted = convert_ingest_manifest(manifest, {content_hash: pdf})

    assert converted["source_file"] == "lecture.pdf"
    assert converted["pages"][0]["blocks"] == []
    assert converted["pages"][1]["blocks"][0]["type"] == "heading"
    assert converted["pages"][1]["blocks"][1]["type"] == "paragraph"


def test_provenance_metrics_bridge_different_architecture_ids() -> None:
    hits = [
        {"source_file": "CH4_Sec1.pdf", "pages": [2, 3]},
        {"source_file": "CH5_Sec1.pdf", "pages": [8]},
        {"source_file": "CH4_Sec1.pdf", "pages": [9]},
    ]
    gold = [
        {"source_file": "CH4_Sec1.pdf", "pages": {3}},
        {"source_file": "CH5_Sec1.pdf", "pages": {7, 8}},
    ]

    metrics = provenance_metrics(hits, gold)

    assert metrics["recall_at_5"] == 1.0
    assert metrics["precision_at_5"] == 2 / 3
    assert metrics["reciprocal_rank"] == 1.0
