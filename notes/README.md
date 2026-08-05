notes -> render exstractor output to markdown notes

1. formatting
  - render_note (ConceptNoteDraft (Python 物件)  →  render_note()  →  markdown 檔案文字(frontmatter + body))
  - parse_note (markdown 檔案文字(已存在於 vault 裡)  →  parse_note()  →  ParsedNote (Python 物件))
  - split_frontmatter (把單一一份 concept note 的檔案文字,切成「metadata 區塊」跟「正文區塊」兩部分)
2. pipeline
  - write_note_for_concept
  - write_notes_for_document
  - write_notes_for_all

```plantext
write_notes_for_document
  ├─ 讀取 & validate manifest JSON
  ├─ 攤平所有 status="ok" section 底下的 concepts
  ├─ 對每個 concept 呼叫 write_note_for_concept
  │     ├─ render_note()      → 生成新版 markdown + hash
  │     ├─ parse_note()       → 讀舊檔案(若存在),做 hash 比對
  │     └─ _atomic_write()    → 真正寫入 vault(若需要)
  └─ 統計 created/updated/unchanged/skipped_conflict,順便找 orphan
```

```python
from notes.writer import write_notes_for_document

result = write_notes_for_document(
    extraction_manifest_path=Path("extractor_output/doc_123.json"),
    vault_dir=Path("vault/"),
)
```
