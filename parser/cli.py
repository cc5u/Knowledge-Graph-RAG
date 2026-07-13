from __future__ import annotations

import argparse
from pathlib import Path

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

    return argument_parser


def main() -> None:
    argument_parser = build_argument_parser()
    arguments = argument_parser.parse_args()

    parsed_document = parse_pdf(arguments.pdf)

    json_path, markdown_path = write_outputs(
        parsed_document,
        arguments.output_dir,
    )

    warning_count = sum(
        len(page["warnings"])
        for page in parsed_document["pages"]
    )

    print(f"Source: {parsed_document['source_file']}")
    print(f"Pages: {parsed_document['page_count']}")
    print(
        "Estimated body font: "
        f"{parsed_document['estimated_body_font_size']} pt"
    )
    print(f"Warnings: {warning_count}")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()