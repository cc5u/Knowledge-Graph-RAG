from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

Status = Literal["ok", "error"]


class BBox(BaseModel):
    left: float
    top: float
    right: float
    bottom: float


class TextBlock(BaseModel):
    kind: Literal["text"] = "text"
    page_number: int
    bbox: BBox
    text: str
    label: str  # Docling's text role: paragraph/heading/caption/list_item/...


class TableBlock(BaseModel):
    kind: Literal["table"] = "table"
    page_number: int
    bbox: BBox
    markdown: str
    num_rows: int
    num_cols: int


class ImageBlock(BaseModel):
    kind: Literal["image"] = "image"
    page_number: int
    bbox: BBox
    image_path: str


Block = Annotated[Union[TextBlock, TableBlock, ImageBlock], Field(discriminator="kind")]


class PageImage(BaseModel):
    page_number: int
    image_path: str
    width: int
    height: int


class IngestManifest(BaseModel):
    doc_id: str
    source_path: str
    source_filename: str
    content_hash: str
    mime_type: str
    ingested_at: datetime
    page_count: int
    pages: list[PageImage]
    blocks: list[Block]
    status: Status
    error: str | None = None
