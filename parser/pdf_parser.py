from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import pymupdf

from .cleaning import (
    is_page_number,
    margin_key,
    normalize_line,
    should_dehyphenate,
    starts_list_item,
)


TOP_MARGIN_RATIO = 0.12
BOTTOM_MARGIN_RATIO = 0.88
REPEATED_MARGIN_RATIO = 0.50


def _font_looks_bold(font_name: str) -> bool:
    name = font_name.lower()

    bold_markers = (
        "bold",
        "black",
        "semibold",
        "semi-bold",
        "demi",
        "heavy",
    )

    return any(marker in name for marker in bold_markers)


def _weighted_median(values: list[tuple[float, int]]) -> float:
    """Calculate a median weighted by text length."""

    if not values:
        return 12.0

    ordered = sorted(values, key=lambda item: item[0])
    total_weight = sum(weight for _, weight in ordered)
    halfway = total_weight / 2

    cumulative = 0

    for value, weight in ordered:
        cumulative += weight

        if cumulative >= halfway:
            return value

    return ordered[-1][0]


def _extract_raw_pages(document: pymupdf.Document) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []

    for page_index, page in enumerate(document):
        page_dict = page.get_text("dict", sort=True)
        page_blocks: list[dict[str, Any]] = []

        for block_index, block in enumerate(page_dict.get("blocks", [])):
            # PyMuPDF type 0 represents a text block.
            if block.get("type") != 0:
                continue

            block_lines: list[dict[str, Any]] = []

            for line in block.get("lines", []):
                spans = line.get("spans", [])

                if not spans:
                    continue

                raw_text = "".join(span.get("text", "") for span in spans)
                text = normalize_line(raw_text)

                if not text:
                    continue

                character_count = sum(
                    len(span.get("text", ""))
                    for span in spans
                )

                bold_character_count = sum(
                    len(span.get("text", ""))
                    for span in spans
                    if _font_looks_bold(span.get("font", ""))
                )

                bold_ratio = (
                    bold_character_count / character_count
                    if character_count
                    else 0.0
                )

                block_lines.append(
                    {
                        "text": text,
                        "bbox": list(line.get("bbox", (0, 0, 0, 0))),
                        "font_size": max(
                            float(span.get("size", 0))
                            for span in spans
                        ),
                        "bold_ratio": bold_ratio,
                        "fonts": sorted(
                            {
                                span.get("font", "")
                                for span in spans
                                if span.get("font")
                            }
                        ),
                    }
                )

            if block_lines:
                page_blocks.append(
                    {
                        "block_index": block_index,
                        "bbox": list(block.get("bbox", (0, 0, 0, 0))),
                        "lines": block_lines,
                    }
                )

        pages.append(
            {
                "page_number": page_index + 1,
                "width": float(page.rect.width),
                "height": float(page.rect.height),
                "blocks": page_blocks,
            }
        )

    return pages


def _is_margin_line(line: dict[str, Any], page_height: float) -> bool:
    y0 = float(line["bbox"][1])
    y1 = float(line["bbox"][3])

    return (
        y0 <= page_height * TOP_MARGIN_RATIO
        or y1 >= page_height * BOTTOM_MARGIN_RATIO
    )


def _find_repeated_margin_keys(
    pages: list[dict[str, Any]],
) -> set[str]:
    """
    Identify strings repeated in the top or bottom margin on many pages.

    Page membership is counted instead of raw occurrences so that duplicate
    text on one page does not artificially increase its frequency.
    """

    if len(pages) < 3:
        return set()

    pages_by_key: dict[str, set[int]] = defaultdict(set)

    for page in pages:
        for block in page["blocks"]:
            for line in block["lines"]:
                if not _is_margin_line(line, page["height"]):
                    continue

                key = margin_key(line["text"])

                if key:
                    pages_by_key[key].add(page["page_number"])

    threshold = max(
        2,
        math.ceil(len(pages) * REPEATED_MARGIN_RATIO),
    )

    return {
        key
        for key, page_numbers in pages_by_key.items()
        if len(page_numbers) >= threshold
    }


def _remove_headers_and_footers(
    pages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    repeated_keys = _find_repeated_margin_keys(pages)

    for page in pages:
        cleaned_blocks: list[dict[str, Any]] = []

        for block in page["blocks"]:
            cleaned_lines: list[dict[str, Any]] = []

            for line in block["lines"]:
                in_margin = _is_margin_line(line, page["height"])
                repeated = margin_key(line["text"]) in repeated_keys

                near_bottom = (
                    float(line["bbox"][3])
                    >= page["height"] * BOTTOM_MARGIN_RATIO
                )
                standalone_page_number = (
                    near_bottom and is_page_number(line["text"])
                )

                if in_margin and repeated:
                    continue

                if standalone_page_number:
                    continue

                cleaned_lines.append(line)

            if cleaned_lines:
                cleaned_block = dict(block)
                cleaned_block["lines"] = cleaned_lines
                cleaned_blocks.append(cleaned_block)

        page["blocks"] = cleaned_blocks

    return pages


def _estimate_body_font_size(
    pages: list[dict[str, Any]],
) -> float:
    weighted_sizes: list[tuple[float, int]] = []

    for page in pages:
        for block in page["blocks"]:
            for line in block["lines"]:
                text_length = max(1, len(line["text"]))

                weighted_sizes.append(
                    (
                        float(line["font_size"]),
                        text_length,
                    )
                )

    return round(_weighted_median(weighted_sizes), 2)


def _merge_block_lines(
    lines: list[dict[str, Any]],
) -> str:
    """
    Join visually wrapped lines while retaining paragraph and list boundaries.
    """

    if not lines:
        return ""

    sections: list[str] = []
    current = lines[0]["text"]
    previous_line = lines[0]

    for line in lines[1:]:
        text = line["text"]

        vertical_gap = (
            float(line["bbox"][1])
            - float(previous_line["bbox"][3])
        )

        approximate_font_size = max(
            float(line["font_size"]),
            float(previous_line["font_size"]),
            1.0,
        )

        visually_separated = (
            vertical_gap > approximate_font_size * 0.75
        )

        new_list_item = starts_list_item(text)

        if visually_separated or new_list_item:
            sections.append(current.strip())
            current = text

        elif should_dehyphenate(current, text):
            current = current[:-1] + text.lstrip()

        else:
            current = f"{current.rstrip()} {text.lstrip()}"

        previous_line = line

    sections.append(current.strip())

    return "\n".join(
        section
        for section in sections
        if section
    )


def _classify_block(
    block: dict[str, Any],
    body_font_size: float,
) -> dict[str, Any]:
    lines = block["lines"]
    text = _merge_block_lines(lines)

    maximum_font_size = max(
        float(line["font_size"])
        for line in lines
    )

    total_characters = sum(
        max(1, len(line["text"]))
        for line in lines
    )

    weighted_bold = sum(
        line["bold_ratio"] * max(1, len(line["text"]))
        for line in lines
    )

    bold_ratio = (
        weighted_bold / total_characters
        if total_characters
        else 0.0
    )

    size_ratio = (
        maximum_font_size / body_font_size
        if body_font_size
        else 1.0
    )

    short_enough_for_heading = len(text) <= 160
    resembles_long_sentence = (
        len(text) > 90
        and text.rstrip().endswith((".", "?", "!", ";"))
    )

    heading_level: int | None = None
    block_type = "paragraph"

    heading_candidate = (
        short_enough_for_heading
        and not resembles_long_sentence
        and (
            size_ratio >= 1.20
            or (
                bold_ratio >= 0.60
                and size_ratio >= 1.02
            )
        )
    )

    if heading_candidate:
        block_type = "heading"

        if size_ratio >= 1.80:
            heading_level = 1
        elif size_ratio >= 1.45:
            heading_level = 2
        else:
            heading_level = 3

    elif any(
        starts_list_item(line["text"])
        for line in lines
    ):
        block_type = "list"

    elif (
        maximum_font_size <= body_font_size * 0.85
        and len(text) <= 250
    ):
        block_type = "caption"

    return {
        "block_index": block["block_index"],
        "type": block_type,
        "heading_level": heading_level,
        "text": text,
        "bbox": block["bbox"],
        "maximum_font_size": round(maximum_font_size, 2),
        "bold_ratio": round(bold_ratio, 3),
        "fonts": sorted(
            {
                font
                for line in lines
                for font in line["fonts"]
            }
        ),
    }


def _block_to_markdown(block: dict[str, Any]) -> str:
    if block["type"] == "heading":
        level = block["heading_level"] or 3
        return f"{'#' * level} {block['text']}"

    return block["text"]


def parse_pdf(pdf_path: Path) -> dict[str, Any]:
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file: {pdf_path}")

    with pymupdf.open(pdf_path) as document:
        raw_pages = _extract_raw_pages(document)

    cleaned_pages = _remove_headers_and_footers(raw_pages)
    body_font_size = _estimate_body_font_size(cleaned_pages)

    parsed_pages: list[dict[str, Any]] = []

    for page in cleaned_pages:
        parsed_blocks = [
            _classify_block(block, body_font_size)
            for block in page["blocks"]
        ]

        visible_character_count = sum(
            len(block["text"])
            for block in parsed_blocks
        )

        warnings: list[str] = []

        if visible_character_count < 20:
            warnings.append(
                "Very little embedded text was found. "
                "This page may require OCR."
            )

        markdown_parts = [
            _block_to_markdown(block)
            for block in parsed_blocks
            if block["text"]
        ]

        parsed_pages.append(
            {
                "page_number": page["page_number"],
                "width": page["width"],
                "height": page["height"],
                "warnings": warnings,
                "blocks": parsed_blocks,
                "markdown": "\n\n".join(markdown_parts),
            }
        )

    return {
        "source_file": pdf_path.name,
        "page_count": len(parsed_pages),
        "estimated_body_font_size": body_font_size,
        "pages": parsed_pages,
    }


def write_outputs(
    parsed_document: dict[str, Any],
    output_directory: Path,
) -> tuple[Path, Path]:
    output_directory.mkdir(parents=True, exist_ok=True)

    source_stem = Path(parsed_document["source_file"]).stem

    json_path = output_directory / f"{source_stem}.parsed.json"
    markdown_path = output_directory / f"{source_stem}.parsed.md"

    json_path.write_text(
        json.dumps(
            parsed_document,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    markdown_pages: list[str] = []

    for page in parsed_document["pages"]:
        page_marker = (
            f"<!-- page: {page['page_number']} -->"
        )

        markdown_pages.append(
            f"{page_marker}\n\n{page['markdown']}".strip()
        )

    markdown_path.write_text(
        "\n\n---\n\n".join(markdown_pages) + "\n",
        encoding="utf-8",
    )

    return json_path, markdown_path