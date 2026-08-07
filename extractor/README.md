extractor -> qwen -> json{notes+tags}

```plaintext
chunking (chunk)
↓
prompts (render_vision_prompt)   ← 1. 組裝 Vision Prompt
↓
client (call_vision)             ← 2. 執行 Vision API 呼叫
↓
prompts (render_section_prompt)  ← 3. 組裝 Text Prompt（含圖片描述）
↓
client (call_text)               ← 4. 執行 Text API 呼叫
↓
parsing (parse_concepts)         ← 5. 解析概念筆記 (Concepts)
```
---
~2 min 11 sec (130.7s) for 15 pages, 23 sections, 5 figures to generate
- sample output:
```json
"heading": "Modern Data Generation",
      "status": "ok",
      "error": null,
      "raw_model_output": null,
      "concepts": [
        {
          "concept_id": "13599abed89075d2-002-00",
          "title": "Implicit Max-Likelihood Modeling",
          "body": "Instead of explicitly modeling the likelihood over data, modern generative models learn an implicit mapping from latent variables to observed space. During training, real samples are used to define a representation $G_w(z)$ where $z$ is drawn from a prior distribution (typically standard normal). This approach avoids direct density estimation and focuses on learning the transformation between latent and observed spaces.",
          "tags": [
            "generative models",
            "implicit modeling",
            "VAEs",
            "latent variables"
          ],
          "source_doc_id": "13599abed89075d2",
          "source_pages": [
            2
          ]
        },
        {
          "concept_id": "13599abed89075d2-002-01",
          "title": "Two-Phase Data Generation Framework",
          "body": "Modern data generation using implicit models operates in two distinct phases separated by a conceptual boundary. The first phase is **training**, where the model $G_w(z)$ learns to map latent variables based on real data samples. The second phase is **generation**, occurring after training, where new samples are created by drawing from the prior distribution and passing them through the learned implicit model.",
          "tags": [
            "data generation",
            "training vs inference",
            "conceptual framework"
          ],
          "source_doc_id": "13599abed89075d2",
          "source_pages": [
            2
          ]
        },
        {
          "concept_id": "13599abed89075d2-002-02",
          "title": "Sampling-Based Generation Procedure",
          "body": "The process of generating new data in modern approaches like VAEs and normalizing flows is primarily driven by sampling. The procedure involves two steps: first, drawing a latent vector $z$ from the prior distribution $Q(z)$ (forward inference), and second, applying the learned implicit transformation to obtain a generated sample $x_* = G_w(z)$. This contrasts with explicit density estimation methods.",
          "tags": [
            "sampling",
            "latent space sampling",
            "normalizing flows"
          ],
          "source_doc_id": "13599abed89075d2",
          "source_pages": [
            2
          ]
```
---

## 具體流程（以「單一 Section」為單位）

split_into_sections(blocks)
↓
for each Section:
↓
_extract_section(doc_id, index, section)


### `_extract_section` 內部執行步驟

#### 1. 處理 Section 內的所有圖片（獨立 Vision 呼叫）

```python
for block in section.blocks:
    if isinstance(block, ImageBlock):
        image_descriptions[block.image_path] = call_vision(
            render_vision_prompt(section, block), 
            block.image_path
        )
獨立呼叫：逐張圖片各自呼叫一次 API，而非整批丟入。若一個 Section 有 3 張圖，會發送 3 次獨立的 ollama.chat 呼叫。

結果儲存：將生成的文字描述存入 image_descriptions 字典（以 image_path 為 key）。

容錯機制：單張圖片失敗不會導致整個 Section 失敗，會寫入佔位符 "[figure description unavailable: ...]".
```

#### 2. 將 Section 內容（文字 + 表格 + 圖片描述）合併為 Markdown
```python
prompt = render_section_prompt(doc_id, section, image_descriptions)
內部呼叫 _render_blocks，依據原始 Block 順序進行渲染：

TextBlock：依 label 轉為對應 Markdown（標題、清單、公式、Code Block 或原樣段落）。

TableBlock：直接使用 Docling 轉好的 .markdown。

ImageBlock：查閱 image_descriptions 字典，替換為：[Figure: 剛才 vision 呼叫產生的描述文字]。

核心特點：最終產生的 Markdown 為純文字，不含任何圖片二進位資料。圖片視覺內容已被「翻譯」成文字，嵌入對應的位置與上下文敘事流中。
```

#### 3. 提交完整 Markdown 抽離 Concept Notes
 ```Python
raw = call_text(prompt)
這是該 Section 唯一一次的文字生成呼叫。

輸入：步驟 2 組裝好的完整 Markdown（外層包覆 Instruction：「從這個 section 抽取零到多個 atomic concept notes」）。

輸出：符合 _CONCEPTS_SCHEMA 格式規範的 JSON 字串。
```

#### 4. 解析並建構正式資料物件
```Python
raw_concepts = parse_concepts(raw)
concepts = [ConceptNoteDraft(...) for ...]
將文字生成結果解析後，組裝成正式的 ConceptNoteDraft 物件清單。
```
