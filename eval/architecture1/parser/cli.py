from __future__ import annotations

import argparse
from pathlib import Path

from .docling_parser import parse_pdf_docling, write_docling_outputs
from .pdf_parser import parse_pdf, write_outputs


def build_argument_parser() -> argparse.ArgumentParser:
    argument_parser = argparse.ArgumentParser(
        description=(
            "Extract structured text from a PDF and produce "
            "JSON and Markdown outputs."
        )
    )

    argument_parser.add_argument(
        "pdf",
        type=Path,
        help="Path to the input PDF.",
    )

    argument_parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed"),
        help="Directory for generated files.",
    )
    argument_parser.add_argument(
        "--backend",
        choices=("docling", "pymupdf"),
        default="docling",
        help="Parser backend. Docling is the structure-aware default.",
    )
    argument_parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Disable Docling OCR for born-digital PDFs.",
    )
    argument_parser.add_argument(
        "--no-tables",
        action="store_true",
        help="Disable Docling table structure recognition.",
    )
    argument_parser.add_argument(
        "--enrich-formulas",
        action="store_true",
        help="Enable Docling formula-to-LaTeX enrichment.",
    )
    argument_parser.add_argument(
        "--describe-pictures",
        action="store_true",
        help="Enable local Docling picture descriptions.",
    )
    argument_parser.add_argument(
        "--extract-charts",
        action="store_true",
        help="Enable Docling chart data extraction.",
    )
    argument_parser.add_argument(
        "--device",
        choices=("auto", "cpu", "mps"),
        default="auto",
        help="Device used by Docling models.",
    )
    argument_parser.add_argument(
        "--num-threads",
        type=int,
        default=4,
        help="Number of CPU threads available to Docling.",
    )
    argument_parser.add_argument(
        "--document-timeout",
        type=float,
        help="Optional Docling per-document timeout in seconds.",
    )
    argument_parser.add_argument(
        "--docling-pipeline",
        choices=("standard", "vlm"),
        default="standard",
        help=(
            "Docling conversion pipeline. VLM conversion still emits a "
            "canonical DoclingDocument."
        ),
    )
    argument_parser.add_argument(
        "--vlm-preset",
        default="granite_docling",
        help="Docling VLM preset used by --docling-pipeline vlm.",
    )
    argument_parser.add_argument(
        "--vlm-engine",
        choices=("auto", "mlx", "transformers"),
        default="auto",
        help="Inference engine for Docling VLM conversion.",
    )

    return argument_parser


def main() -> None:
    argument_parser = build_argument_parser()
    arguments = argument_parser.parse_args()

    if arguments.backend == "docling":
        parsed_document = parse_pdf_docling(
            arguments.pdf,
            pipeline=arguments.docling_pipeline,
            do_ocr=not arguments.no_ocr,
            do_tables=not arguments.no_tables,
            enrich_formulas=arguments.enrich_formulas,
            describe_pictures=arguments.describe_pictures,
            extract_charts=arguments.extract_charts,
            device=arguments.device,
            num_threads=arguments.num_threads,
            document_timeout=arguments.document_timeout,
            vlm_preset=arguments.vlm_preset,
            vlm_engine=arguments.vlm_engine,
        )
        json_path, markdown_path = write_docling_outputs(
            parsed_document,
            arguments.output_dir,
        )
    else:
        parsed_document = parse_pdf(arguments.pdf)
        json_path, markdown_path = write_outputs(
            parsed_document,
            arguments.output_dir,
        )

    warning_count = (
        len(parsed_document["warnings"])
        if arguments.backend == "docling"
        else sum(
            len(page["warnings"])
            for page in parsed_document["pages"]
        )
    )

    print(f"Source: {parsed_document['source_file']}")
    print(f"Backend: {arguments.backend}")
    if arguments.backend == "docling":
        print(f"Docling pipeline: {arguments.docling_pipeline}")
    print(f"Pages: {parsed_document['page_count']}")
    if "estimated_body_font_size" in parsed_document:
        print(
            "Estimated body font: "
            f"{parsed_document['estimated_body_font_size']} pt"
        )
    print(f"Warnings: {warning_count}")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()
