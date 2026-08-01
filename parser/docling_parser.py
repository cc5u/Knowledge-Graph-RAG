from __future__ import annotations

import json
from importlib.metadata import version
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 2


def _item_type(label: str) -> str:
    if label in {"title", "section_header"}:
        return "heading"
    if label == "list_item":
        return "list"
    return label


def _item_text(item: Any, document: Any) -> str:
    text = getattr(item, "text", None)
    if isinstance(text, str):
        return text.strip()

    label = getattr(getattr(item, "label", None), "value", "")
    if label in {"table", "document_index"}:
        return item.export_to_markdown(document).strip()
    if label in {"picture", "chart"}:
        from docling_core.types.doc import ImageRefMode

        return item.export_to_markdown(
            document,
            image_mode=ImageRefMode.PLACEHOLDER,
        ).strip()
    return ""


def _normalize_docling_document(document: Any) -> list[dict[str, Any]]:
    """Create an inspection-friendly page/block view from a DoclingDocument."""

    pages: dict[int, dict[str, Any]] = {}
    for page_number, page in sorted(document.pages.items()):
        pages[int(page_number)] = {
            "page_number": int(page_number),
            "width": float(page.size.width),
            "height": float(page.size.height),
            "warnings": [],
            "blocks": [],
            "markdown": document.export_to_markdown(page_no=int(page_number)),
        }

    for item, _level in document.iterate_items(traverse_pictures=True):
        text = _item_text(item, document)
        if not text:
            continue

        label = getattr(getattr(item, "label", None), "value", "other")
        provenance = [
            prov.model_dump(mode="json")
            for prov in getattr(item, "prov", [])
        ]
        page_numbers = sorted(
            {
                int(prov["page_no"])
                for prov in provenance
                if prov.get("page_no") is not None
            }
        )

        if not page_numbers:
            continue

        for page_number in page_numbers:
            if page_number not in pages:
                continue
            page_provenance = [
                prov
                for prov in provenance
                if int(prov["page_no"]) == page_number
            ]
            block = {
                "block_index": len(pages[page_number]["blocks"]),
                "element_id": item.self_ref,
                "type": _item_type(label),
                "docling_label": label,
                "heading_level": (
                    int(getattr(item, "level", 1))
                    if label in {"title", "section_header"}
                    else None
                ),
                "text": text,
                "pages": page_numbers,
                "bbox": (
                    page_provenance[0]["bbox"]
                    if page_provenance
                    else None
                ),
                "provenance": provenance,
                "parent_ref": (
                    item.parent.cref
                    if getattr(item, "parent", None) is not None
                    else None
                ),
            }
            pages[page_number]["blocks"].append(block)

    return list(pages.values())


def parse_pdf_docling(
    pdf_path: Path,
    *,
    do_ocr: bool = True,
    do_tables: bool = True,
    enrich_formulas: bool = False,
    describe_pictures: bool = False,
    extract_charts: bool = False,
    infer_heading_hierarchy: bool = True,
    device: str = "auto",
    num_threads: int = 4,
    document_timeout: float | None = None,
) -> dict[str, Any]:
    """Parse a PDF into a canonical Docling document plus a page/block view."""

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file: {pdf_path}")
    if num_threads < 1:
        raise ValueError("num_threads must be positive")

    from docling.datamodel.accelerator_options import AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pipeline_options = PdfPipelineOptions(
        document_timeout=document_timeout,
        accelerator_options=AcceleratorOptions(
            num_threads=num_threads,
            device=device,
        ),
        enable_remote_services=False,
        do_ocr=do_ocr,
        do_table_structure=do_tables,
        do_formula_enrichment=enrich_formulas,
        do_picture_description=describe_pictures,
        do_chart_extraction=extract_charts,
    )
    pipeline_options.heading_hierarchy_options.enabled = (
        infer_heading_hierarchy
    )

    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=pipeline_options,
            )
        }
    )
    result = converter.convert(pdf_path)
    document = result.document
    pages = _normalize_docling_document(document)
    errors = [
        error.model_dump(mode="json")
        for error in result.errors
    ]

    for error in errors:
        page_number = error.get("page_no")
        message = error.get("error_message", "Unknown Docling error")
        if page_number is None:
            continue
        page_index = int(page_number) - 1
        if 0 <= page_index < len(pages):
            pages[page_index]["warnings"].append(message)

    return {
        "schema_version": SCHEMA_VERSION,
        "source_file": pdf_path.name,
        "page_count": len(document.pages),
        "parser": {
            "backend": "docling",
            "docling_version": version("docling"),
            "conversion_status": result.status.value,
            "options": {
                "do_ocr": do_ocr,
                "do_tables": do_tables,
                "enrich_formulas": enrich_formulas,
                "describe_pictures": describe_pictures,
                "extract_charts": extract_charts,
                "infer_heading_hierarchy": infer_heading_hierarchy,
                "device": device,
                "num_threads": num_threads,
            },
            "versions": result.version.model_dump(mode="json"),
        },
        "warnings": errors,
        "pages": pages,
        "docling_document": document.export_to_dict(),
    }


def write_docling_outputs(
    parsed_document: dict[str, Any],
    output_directory: Path,
) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)
    source_stem = Path(parsed_document["source_file"]).stem
    json_path = output_directory / f"{source_stem}.parsed.json"
    markdown_path = output_directory / f"{source_stem}.parsed.md"

    json_path.write_text(
        json.dumps(parsed_document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    markdown_pages = [
        (
            f"<!-- page: {page['page_number']} -->\n\n"
            f"{page['markdown']}"
        ).strip()
        for page in parsed_document["pages"]
    ]
    markdown_path.write_text(
        "\n\n---\n\n".join(markdown_pages) + "\n",
        encoding="utf-8",
    )
    return json_path, markdown_path
