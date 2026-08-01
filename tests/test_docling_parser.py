from docling_core.types.doc import (
    BoundingBox,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    Size,
)

from parser.docling_parser import _normalize_docling_document


def _provenance(page_number: int, text_length: int) -> ProvenanceItem:
    return ProvenanceItem(
        page_no=page_number,
        bbox=BoundingBox(l=10, t=10, r=100, b=30),
        charspan=(0, text_length),
    )


def test_normalize_docling_document_preserves_structure_and_provenance() -> None:
    document = DoclingDocument(name="lecture")
    document.add_page(1, Size(width=612, height=792))
    document.add_heading(
        "Generative Models",
        level=2,
        prov=_provenance(1, 17),
    )
    document.add_text(
        DocItemLabel.PARAGRAPH,
        "Models learn a data distribution.",
        prov=_provenance(1, 33),
    )

    pages = _normalize_docling_document(document)

    assert len(pages) == 1
    assert pages[0]["width"] == 612
    assert pages[0]["blocks"][0]["type"] == "heading"
    assert pages[0]["blocks"][0]["heading_level"] == 2
    assert pages[0]["blocks"][1]["pages"] == [1]
    assert pages[0]["blocks"][1]["element_id"].startswith("#/texts/")
    assert "Generative Models" in pages[0]["markdown"]
