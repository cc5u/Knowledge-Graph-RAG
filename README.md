要執行都是直接呼叫各個folder的pipeline的function即可
ingest -> extract -> entity -> graph& vector
rag

執行範例 :
scripts/ run_pipeline.py

# Project: Zettelkasten Knowledge App

## What this is
PDF/image ingestion → LLM concept-note extraction → entity resolution → dual storage: Neo4j for
the entity graph, Chroma for embeddings/semantic search. 
`output/extractor/*.json` is the sole authoritative store.

## Stack
- Python 3.11, uv for deps
- Docling (`VlmPipeline`) for document recognition in `ingest/` — defaults to the local
  Granite-Docling model (`GRANITEDOCLING_TRANSFORMERS`), no external server required. An
  Ollama/`qwen3.5:9b` backend exists as an explicit fallback (`INGEST_VLM_BACKEND=ollama-qwen`)
  but is unverified for recognition quality — see "Known limitations" below.
- Ollama running `qwen3.5:9b` locally for concept-note extraction in `extractor/` (text-only —
  it operates on already-recognized structured content, plus a targeted vision call only for
  figures that need describing)
- Neo4j (local docker) for the entity graph — derived index, not authoritative
- Chroma (local) for embeddings — derived index, not authoritative. `entity_resolution/` uses
  chromadb's bundled default embedding function (ONNX `all-MiniLM-L6-v2`, 384-dim) for its own
  transient dedup-blocking similarity, never persisted. `vectorstore/`'s persistent RAG index uses
  a different, better-suited model — Ollama `nomic-embed-text` (768-dim, 8192-token context,
  avoids the truncation-before-embedding MiniLM would otherwise require) — these are independent
  choices for independent purposes, not meant to be shared/reused across stages.

## Architecture
```
ingest/ -> extractor/ -> entity_resolution/ -> graphdb/
                       -> vectorstore/ (entity_resolution/'s output optionally enriches this)
                                    |
                                   rag/
                                    
```

- `ingest/` — pulls in source PDFs/images and performs recognition via Docling: text, tables,
  and structural labels (heading/list_item/formula/...), all with page/bbox provenance. This is
  the only stage that does OCR/vision — everything downstream consumes already-recognized content.
- `extractor/` — reads `ingest/`'s structured blocks and calls Ollama (`qwen3.5:9b`) to draft
  concept notes, writing `output/extractor/<doc_id>.json`. Chunks by heading transitions (using
  `ingest/`'s own structural labels, not page boundaries) so one call covers one coherent section.
  No OCR/vision responsibility here — that already happened in `ingest/`; the one exception is a
  targeted vision call when a section contains an embedded figure that needs describing. This is
  the authoritative data for every downstream stage.
- `entity_resolution/` — reads `output/extractor/*.json` directly, dedupes and links entities
  across notes. Candidate-pair judgments are cached across runs (keyed on the sorted concept_id
  pair, since content-addressed doc_ids mean a concept_id's content can't silently change) — a
  new document only pays LLM cost for pairs touching its own new notes, not for re-judging every
  pair between two already-resolved old notes.
- `graphdb/` — rebuilds the Neo4j graph from resolved entities. `Concept` nodes are enriched
  with the full note content (`title`, `body`, `tags`, `source_doc_id`, `source_pages`,
  `source_filename`) read directly from `output/extractor/*.json`, so `frontend/` can fetch an
  `Entity` and render every member concept's note without a second lookup elsewhere. Fully
  disposable/rebuildable.
- `vectorstore/` — syncs Chroma embeddings from `output/extractor/*.json` content. Diffs against
  what's already indexed rather than wiping and re-embedding everything: a note whose content
  hash is unchanged since last run is skipped entirely; if only its `entity_id` enrichment moved
  (re-clustering), it gets a metadata-only refresh reusing the existing embedding, never a fresh
  model call. Stale notes (no longer in `output/extractor/*.json`) are deleted by id. Still fully
  disposable/rebuildable — a full resync is just the degenerate case where everything is new.
- `rag/` — retrieves relevant notes via `vectorstore/`'s `search()` and calls Ollama (`qwen3.5:9b`)
  to generate a grounded, cited answer. Not authoritative; fully re-derivable by re-querying
  `vectorstore/` and re-generating. Citations are every retrieved note, not model-self-reported,
  so provenance is always correct even if the answer generation itself fails.
- `frontend/` — user-facing app; reads `graphdb/`/`vectorstore/` for graph, semantic-search, and
  note-content display — `graphdb`'s enriched `Concept` nodes carry everything needed to render a
  note without a second lookup elsewhere.

Intermediate hand-offs between `ingest/` → `extractor/` → `entity_resolution/` go through JSON
files in `output/<stage>/`. Don't couple stages directly — always go through the file contract.

## The source-of-truth rule
`output/extractor/*.json` is the authoritative data in this system. Neo4j and Chroma are both
derived and must be fully reconstructible from it at any time.

- `graphdb/` and `vectorstore/` are both derived from `output/extractor/*.json` and safe to wipe
  and rebuild at any time. Never treat data that exists only in Neo4j or Chroma as real — if it's
  not in an extractor JSON manifest, it doesn't exist.
- If Neo4j or Chroma ever disagree with `output/extractor/*.json`, the extractor output wins.
  Fix the divergence by rebuilding the derived store, never by hand-patching it.

## Known limitations
- Handwriting recognition quality is deliberately deferred, not solved. The default backend
  (Granite-Docling) handles typed text and tables well — verified against a real 24-page lecture
  deck (correct structural labels, clean LaTeX transcription of equations) and a table page
  (cell-perfect Markdown extraction) — but failed badly on a real handwritten math sample: on one
  page it entered a repetition loop and never recovered, producing hundreds of garbage blocks
  before hitting its generation cap. The Ollama/`qwen3.5:9b` fallback exists for this case but its
  own recognition quality has never been verified. Revisit when handwriting support matters.


## Layout

```
ingest/             # Docling-based document recognition (text, tables, structure)
extractor/           # Ollama (qwen3.5:9b) concept-note extraction — the authoritative output
entity_resolution/   # dedupe and link entities across documents (reads extractor output directly)
graphdb/             # Neo4j writer
vectorstore/         # Chroma writer
rag/                 # retrieval-augmented Q&A over vectorstore/ + graphdb/
frontend/            # user-facing app (not yet implemented)
output/<stage>/      # JSON file contract between stages
tests/               # test suite
```

## Setup

```bash
uv sync
docker-compose up -d      # starts local Neo4j
ollama run qwen3.5:9b     # local LLM used by extractor/, entity_resolution/, and rag/
```

## Commands

```bash
pytest                                                    # run tests
docker-compose up -d                                      # start local DBs
scripts/run.ps1 scripts/run_pipeline.py path/to/doc.pdf   # ingest a document end-to-end
```

## Evaluation and Apple Silicon worker

The backend supports a native Apple Silicon RQ worker using Granite-Docling MLX while FastAPI,
Redis, and Neo4j remain in Docker. It also exposes vector-only versus graph-enabled RAG, ordered
evaluation traces, validated used-source IDs, and a Ragas-ready paired experiment. See
[`backend/README.md`](backend/README.md) for native worker setup and
[`evaluation/README.md`](evaluation/README.md) for the evaluation workflow.

# Backend
FastAPI, background-worker, Docker, and API usage instructions are in
[`backend/README.md`](backend/README.md).
