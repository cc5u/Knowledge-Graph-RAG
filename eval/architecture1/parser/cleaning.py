from __future__ import annotations

import re


MULTISPACE_RE = re.compile(r"[ \t]+")
PAGE_NUMBER_RE = re.compile(
    r"^(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?$",
    flags=re.IGNORECASE,
)
BULLET_RE = re.compile(
    r"^\s*(?:[-*•◦▪‣]|\d+[.)]|[A-Za-z][.)])\s+"
)

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


def normalize_line(text: str) -> str:
    """Normalize common artifacts while preserving visible text."""

    text = text.replace("\u00a0", " ")  # Non-breaking space
    text = text.replace("\u00ad", "")   # Soft hyphen

    for ligature, replacement in LIGATURES.items():
        text = text.replace(ligature, replacement)

    text = MULTISPACE_RE.sub(" ", text).strip()

    # Convert common PDF bullet characters into Markdown bullets.
    text = re.sub(r"^[•◦▪‣]\s*", "- ", text)

    return text


def margin_key(text: str) -> str:
    """
    Produce a normalized key for repeated-header/footer detection.

    Numbers are replaced so that strings such as "Page 1 of 20" and
    "Page 2 of 20" are treated as the same repeated pattern.
    """

    text = normalize_line(text).lower()
    text = re.sub(r"\d+", "<number>", text)
    return text


def is_page_number(text: str) -> bool:
    return bool(PAGE_NUMBER_RE.fullmatch(normalize_line(text)))


def starts_list_item(text: str) -> bool:
    return bool(BULLET_RE.match(text))


def should_dehyphenate(previous: str, following: str) -> bool:
    """
    Join:
        gener-
        ative

    as:
        generative

    The lowercase requirement reduces the chance of modifying a genuine
    hyphenated term at a sentence or proper-name boundary.
    """

    return (
        previous.endswith("-")
        and bool(following)
        and following[0].islower()
        and not previous.endswith("--")
    )