from extractor.chunking import Section
from ingest.schema import Block, ImageBlock, TableBlock, TextBlock

_HEADING_LABELS = {"section_header", "title", "heading"}


def _render_text_block(block: TextBlock) -> str:
    if block.label in _HEADING_LABELS:
        return f"## {block.text}"
    if block.label == "list_item":
        return f"- {block.text}"
    if block.label == "formula":
        return f"$$ {block.text} $$"
    if block.label == "code":
        return f"```\n{block.text}\n```"
    return block.text


def _render_blocks(blocks: list[Block], image_descriptions: dict[str, str]) -> str:
    rendered: list[str] = []
    for block in blocks:
        if isinstance(block, TextBlock):
            rendered.append(_render_text_block(block))
        elif isinstance(block, TableBlock):
            rendered.append(block.markdown)
        elif isinstance(block, ImageBlock):
            description = image_descriptions.get(block.image_path, "(no description available)")
            rendered.append(f"[Figure: {description}]")
    return "\n\n".join(rendered)


def _neighboring_caption(section: Section, image_block: ImageBlock) -> str | None:
    index = next(i for i, b in enumerate(section.blocks) if b is image_block)
    for neighbor_index in (index - 1, index + 1):
        if 0 <= neighbor_index < len(section.blocks):
            neighbor = section.blocks[neighbor_index]
            if isinstance(neighbor, TextBlock) and neighbor.label == "caption":
                return neighbor.text
    return None


def render_vision_prompt(section: Section, image_block: ImageBlock) -> str:
    caption = _neighboring_caption(section, image_block)
    context = f'This figure appears in the section "{section.heading}"'
    if caption is not None:
        context += f', captioned: "{caption}"'
    return f"{context}. Describe this figure briefly and factually."


def render_section_prompt(doc_id: str, section: Section, image_descriptions: dict[str, str]) -> str:
    body = _render_blocks(section.blocks, image_descriptions)
    return (
        f'Extract zero or more atomic concept notes from the following section, titled '
        f'"{section.heading}", from document {doc_id}. Each concept should be a self-contained '
        f"idea with a clear title, an explanatory body, and a few descriptive tags. If the "
        f"section contains nothing worth extracting as a standalone concept, return an empty "
        f"list.\n\n{body}"
    )
