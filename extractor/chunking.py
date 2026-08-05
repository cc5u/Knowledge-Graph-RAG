from dataclasses import dataclass, field

from ingest.schema import Block, TextBlock

HEADING_LABELS = {"section_header", "title", "heading"}
UNTITLED_HEADING = "(untitled)"


@dataclass
class Section:
    heading: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def pages(self) -> list[int]:
        return sorted({b.page_number for b in self.blocks})


def split_into_sections(blocks: list[Block]) -> list[Section]:
    """Group a document's ordered blocks into heading-delimited sections. A heading block
    starts a new section (and is itself included in it); content before the first heading
    (or a document with no headings at all) becomes a single "(untitled)" section."""
    sections: list[Section] = []
    current = Section(heading=UNTITLED_HEADING)

    for block in blocks:
        is_heading = isinstance(block, TextBlock) and block.label in HEADING_LABELS
        if is_heading:
            if current.blocks:
                sections.append(current)
            current = Section(heading=block.text)
        current.blocks.append(block)

    if current.blocks:
        sections.append(current)

    return sections
