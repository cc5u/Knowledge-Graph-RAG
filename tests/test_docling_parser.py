import pytest
from docling_core.types.doc import (
    BoundingBox,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    Size,
)

from parser.docling_parser import (
    _build_docling_format_option,
    _normalize_docling_document,
)


def _format_option(pipeline: str, **overrides):
    settings = {
        "pipeline": pipeline,
        "do_ocr": True,
        "do_tables": True,
        "enrich_formulas": False,
        "describe_pictures": False,
        "extract_charts": False,
        "infer_heading_hierarchy": True,
        "device": "cpu",
        "num_threads": 2,
        "document_timeout": None,
        "vlm_preset": "granite_docling",
        "vlm_engine": "auto",
    }
    settings.update(overrides)
    return _build_docling_format_option(**settings)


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


def test_build_standard_docling_pipeline() -> None:
    from docling.pipeline.standard_pdf_pipeline import StandardPdfPipeline

    option, metadata = _format_option("standard")

    assert option.pipeline_cls is StandardPdfPipeline
    assert option.pipeline_options.do_ocr is True
    assert option.pipeline_options.do_table_structure is True
    assert metadata == {"pipeline": "standard"}


def test_build_vlm_docling_pipeline_retains_structured_converter() -> None:
    from docling.pipeline.vlm_pipeline import VlmPipeline

    option, metadata = _format_option("vlm")

    assert option.pipeline_cls is VlmPipeline
    assert option.pipeline_options.enable_remote_services is False
    assert metadata["pipeline"] == "vlm"
    assert metadata["vlm_preset"] == "granite_docling"
    assert metadata["vlm_model"].startswith("Granite-Docling")


def test_rejects_unknown_docling_pipeline() -> None:
    with pytest.raises(ValueError, match="pipeline must be one of"):
        _format_option("unknown")
