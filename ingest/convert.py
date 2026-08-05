from pathlib import Path

from docling_core.types.doc import DoclingDocument, PictureItem, TableItem, TextItem
from docling_core.types.doc.document import ProvenanceItem

from ingest.schema import BBox, Block, ImageBlock, PageImage, TableBlock, TextBlock


def _bbox(prov: ProvenanceItem) -> BBox:
    b = prov.bbox
    return BBox(left=b.l, top=b.t, right=b.r, bottom=b.b)


def _page_number(item) -> int:
    return item.prov[0].page_no


def _crop_picture(doc: DoclingDocument, item: PictureItem):
    # PictureItem.get_image() returns item.image directly when the pipeline populated
    # it, which for the VLM pipeline is cropped at the wrong scale. Reimplement
    # DocItem.get_image()'s page-crop path ourselves to always derive the crop from the
    # correctly-rendered full page image + bbox instead.
    prov = item.prov[0]
    page = doc.pages.get(prov.page_no)
    if page is None or page.size is None or page.image is None:
        return None
    page_image = page.image.pil_image
    if not page_image:
        return None
    crop_bbox = prov.bbox.to_top_left_origin(page_height=page.size.height).scale_to_size(
        old_size=page.size, new_size=page.image.size
    )
    return page_image.crop(crop_bbox.as_tuple())


def _convert_pages(doc: DoclingDocument, pages_dir: Path) -> list[PageImage]:
    pages = []
    for page_no, page in sorted(doc.pages.items()):
        if page.image is None:
            continue
        image = page.image.pil_image
        pages_dir.mkdir(parents=True, exist_ok=True)
        image_path = pages_dir / f"page_{page_no:04d}.png"
        image.save(image_path, format="PNG")
        pages.append(
            PageImage(
                page_number=page_no,
                image_path=str(image_path),
                width=page.size.width,
                height=page.size.height,
            )
        )
    return pages


def _convert_blocks(doc: DoclingDocument, pictures_dir: Path) -> list[Block]:
    blocks: list[Block] = []
    picture_index = 0

    for item, _level in doc.iterate_items():
        if not getattr(item, "prov", None):
            continue

        if isinstance(item, TableItem):
            blocks.append(
                TableBlock(
                    page_number=_page_number(item),
                    bbox=_bbox(item.prov[0]),
                    markdown=item.export_to_markdown(doc=doc),
                    num_rows=item.data.num_rows,
                    num_cols=item.data.num_cols,
                )
            )
        elif isinstance(item, PictureItem):
            image = _crop_picture(doc, item)
            if image is None:
                continue
            picture_index += 1
            pictures_dir.mkdir(parents=True, exist_ok=True)
            image_path = pictures_dir / f"picture_{picture_index:04d}.png"
            image.save(image_path, format="PNG")
            blocks.append(
                ImageBlock(
                    page_number=_page_number(item),
                    bbox=_bbox(item.prov[0]),
                    image_path=str(image_path),
                )
            )
        elif isinstance(item, TextItem):
            if not item.text.strip():
                continue
            blocks.append(
                TextBlock(
                    page_number=_page_number(item),
                    bbox=_bbox(item.prov[0]),
                    text=item.text,
                    label=item.label.value,
                )
            )

    return blocks


def convert_document(doc: DoclingDocument, doc_dir: Path) -> tuple[list[PageImage], list[Block]]:
    """Map a DoclingDocument to our own (pages, blocks) shapes, writing page/picture PNGs
    into doc_dir. Never returns or exposes Docling's native types to callers."""
    pages = _convert_pages(doc, doc_dir)
    blocks = _convert_blocks(doc, doc_dir)
    return pages, blocks
