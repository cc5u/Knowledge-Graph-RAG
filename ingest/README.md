ingest -> docling

1. hash
2. 呼叫docling api
3. 直接把整個檔案丟給docling -> 他內部default是切四頁四頁來讀 (這邊純呼叫沒有任何改動)
4. convert -> 1. 將docling 輸出(imageitem, textitem, tableitem)轉為自定義block(imageblock, textblock ..) 定義在schema 2. 將每一頁都輸出為png方便之後ui要秀出resource時使用
5. pipeline -> 串接以上流程
呼叫方法:


```python
from pathlib import Path
from ingest.pipeline import ingest_file

granite_manifest = ingest_file(("input_path"), ("output_path"), backend="granite-docling") -> 這邊可以切換model 預設為docling 要加其他model在docling_config更改
```
----------------------------------------------------------------------------------------------------------------------------------------------------------------
highlight標出input值 :
```python

from pathlib import Path

from PIL import Image, ImageDraw

from ingest.pipeline import ingest_file
from ingest.schema import TextBlock

pdf = Path("CH5_SEC1.pdf")

granite_manifest = ingest_file(pdf, Path("output/test_granite"), backend="granite-docling")


def highlight_box(image: Image.Image, bbox, color: str = "red", width: int = 3) -> None:
    ImageDraw.Draw(image).rectangle((bbox.left, bbox.top, bbox.right, bbox.bottom), outline=color, width=width)


def search_and_highlight(manifest, keyword: str, out_dir: Path) -> None:
    blocks = manifest.blocks
    matched_blocks = [
        block for block in blocks if isinstance(block, TextBlock) and keyword.lower() in block.text.lower()
    ]
    print(f"{keyword!r}: {len(matched_blocks)} matching block(s)")

    pages_by_number = {p.page_number: p for p in manifest.pages}
    page_images: dict[int, Image.Image] = {}
    for block in matched_blocks:
        page_number = block.page_number
        if page_number not in page_images:
            page_images[page_number] = Image.open(pages_by_number[page_number].image_path).convert("RGB")
        highlight_box(page_images[page_number], block.bbox)

    out_dir.mkdir(parents=True, exist_ok=True)
    for page_number, page_image in page_images.items():
        out_path = out_dir / f"page_{page_number:04d}_highlighted.png"
        page_image.save(out_path)
        print(f"wrote {out_path}")


search_and_highlight(granite_manifest, "Docling", Path("output/test_granite/highlighted"))
search_and_highlight(granite_manifest, "Gaussian", Path("output/test_granite/highlighted"))
```
