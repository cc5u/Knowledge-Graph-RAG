# Architecture 1 reference implementation

> This directory is an isolated snapshot of branch
> `architecture1-controlled-eval` at commit `740850d`. It is retained for
> reproducibility and comparison; the production application at the repository
> root uses Architecture 2. Run the commands below from this directory so its
> imports and runtime paths remain isolated:
>
> ```bash
> cd eval/architecture1
> ```
>
> Source PDFs, generated databases, runtime output, and the original test trees
> are intentionally omitted. The complete development history and tests remain
> available on the source branch.

## Architecture 1 overview

Local GraphRAG indexing and hybrid retrieval pipeline for course PDFs. It creates
two provenance-preserving indexes from the same chunks, then combines them at
query time:

For end-to-end testing through FastAPI, Redis/RQ, Chroma, and Neo4j, use the
[Architecture 1 backend](backend/README.md). It intentionally uses port `8001`
and isolated runtime stores, so it can run beside Architecture 2 without
overwriting its experiment data.

```text
PDF -> standard/VLM Docling -> canonical DoclingDocument
                              |-> parent note units -> Qwen generated notes
                              `-> retrieval segments
                                  |-> Nomic embeddings -> ChromaDB
                                  `-> Qwen extraction -> Neo4j

Question -> Chroma semantic search -> source chunk IDs
                                  -> Neo4j entity anchors -> 1-2 hop expansion
                                  -> inspectable hybrid retrieval result
```

## Setup

The Conda environment is named `ece1508`:

```bash
conda env update -n ece1508 -f environment.yml
conda activate ece1508
```

Install and start Ollama separately, then create the project model:

```bash
ollama create qwen3.5-9b-32k -f Modelfile.qwen3.5-9b-32k
ollama pull nomic-embed-text
ollama pull gemma3:12b
python scripts/check_ollama.py
```

The configured model is also the default for graph extraction, note generation,
grounded answers, and evaluation. To select it explicitly:

```bash
python -m graph.cli data/processed/CH0.chunks.json \
  --model qwen3.5-9b-32k \
  --output data/extractions/CH0.knowledge.jsonl
```

The custom model uses the 6.6 GB Q4 build and configures a 32,768-token context,
2,048-token output ceiling, deterministic sampling, and temperature zero. A
larger context increases KV-cache memory and does not improve this pipeline when
each extraction request contains only one retrieval segment. Options supplied by
the Python client take precedence; graph extraction uses an 8,192-token runtime
context with a 1,000-token first attempt and a 1,600-token retry. Note generation
retains the full 32,768-token context for larger parent source units.

The first Docling parse downloads the official layout and table model weights.
Chunk sizing uses the `BAAI/bge-small-en-v1.5` tokenizer, while retrieval uses
Ollama `nomic-embed-text:latest`. The tokenizer is only a boundary-counting
implementation detail and is not the vector embedding model.

The Neo4j service runs in Docker. Create the ignored local environment file and
start it with:

```bash
cp .env.example .env
# Edit .env and choose a password.
docker compose up -d
export NEO4J_PASSWORD="$(sed -n 's/^NEO4J_PASSWORD=//p' .env)"
```

Neo4j Browser is available at `http://localhost:7474` and Bolt connections use
`neo4j://localhost:7687`. The default username is `neo4j`.
See [docs/neo4j_browser.md](docs/neo4j_browser.md) for graph-view queries and a
short interface guide.

## 1. Parse a PDF

```bash
python -m parser.cli data/raw/CH0.pdf
```

Outputs:

- `data/processed/CH0.parsed.json`: canonical Docling document plus a normalized
  page/block inspection view
- `data/processed/CH0.parsed.md`: human-readable inspection copy

Docling is the default backend. It enables local OCR and table structure
recognition by default. Optional enrichments are deliberately opt-in because
they require extra models and add substantial runtime:

```bash
python -m parser.cli data/raw/1010.3003v1.pdf \
  --no-ocr \
  --enrich-formulas
```

Useful controls include `--no-ocr`, `--no-tables`, `--enrich-formulas`,
`--describe-pictures`, `--extract-charts`, and `--device auto|cpu|mps`.
Use `--backend pymupdf` to run the previous lightweight parser for comparison.
MPS is only available when the active PyTorch build exposes it; `auto` safely
falls back to CPU.

For visually difficult PDFs, run Docling's VLM pipeline instead:

```bash
python -m parser.cli data/raw/CH0.pdf \
  --docling-pipeline vlm \
  --vlm-preset granite_docling \
  --vlm-engine auto
```

`--vlm-preset` accepts a Docling VLM preset and `--vlm-engine` selects `auto`,
`mlx`, or `transformers`. The VLM result is retained as a canonical serialized
`DoclingDocument`; Markdown remains only the human-readable inspection output.

## 2. Create chunks

```bash
python -m chunker.cli data/processed/CH0.parsed.json \
  --max-tokens 350 \
  --parent-max-tokens 1200
```

Outputs:

- `data/processed/CH0.chunks.json`: machine-readable embedding/extraction input
- `data/processed/CH0.chunks.md`: parent note units and retrieval boundaries

For Docling artifacts, the `HybridChunker` uses the tokenizer from
`BAAI/bge-small-en-v1.5`. Pass `--tokenizer-model` to change this independently
of the vector embedding model. The artifact contains:

- `notes`: coherent, larger source units intended to become user-facing notes;
- `chunks`: smaller retrieval segments indexed by ChromaDB;
- `parent_note_id` on every retrieval segment;
- deterministic IDs, page numbers, section paths, and Docling element references.

Tables retain repeated headers when they are split. An indivisible table row can
occasionally exceed the target token count; such segments are explicitly marked
with `over_token_limit`, and the artifact reports `oversized_chunk_count`.
Legacy PyMuPDF artifacts continue to use the previous section-aware chunker.
See [docs/docling_ingestion.md](docs/docling_ingestion.md) for the artifact
contract, smoke results, and migration notes.

## 3. Generate grounded study notes

```bash
python -m notes.cli data/processed/CH0.chunks.json \
  --output data/extractions/CH0.generated-notes.jsonl
```

This stage uses `qwen3.5-9b-32k` to generate one structured study note from each
parent source unit. Each key point, important concept, and equation must cite one
or more exact retrieval-segment IDs belonging to that parent. The command
checkpoints one JSONL record at a time and also writes
`data/extractions/CH0.generated-notes.md`. Generated-note records preserve the
parent note ID, document ID, source pages, child segment IDs, source-content hash,
and model name. Use `--limit 1` for a smoke test and rerun normally to resume.

## 4. Embed and store in ChromaDB

```bash
python -m embeddings.cli index data/processed/CH0.chunks.json \
  --collection ece1508_course_materials \
  --replace-documents
```

This encodes documents with `nomic-embed-text:latest` and the required
`search_document:` prefix, then idempotently upserts the unit-normalized vectors
into the persistent database at `data/chroma/`. Queries use the corresponding
`search_query:` prefix. The Chroma collection stores a fingerprint covering the
resolved Ollama model digest, dimensions, prefixes, input template, truncation,
and distance function; a populated incompatible or legacy collection is rejected
instead of silently mixing vector spaces.
Running the same command again updates the same chunk IDs instead of creating
duplicates. `--replace-documents` first removes every existing vector with the
same document ID. Use it whenever reparsing or rechunking can change chunk IDs;
omit it for a normal idempotent upsert with unchanged boundaries.

Run a similarity-search smoke test:

```bash
python -m embeddings.cli query "What is a generative model?" \
  --collection ece1508_course_materials \
  --results 3
```

The response contains the matched chunk text, cosine distance, document ID,
source file, pages, and section path.

## 5. Extract graph-ready knowledge

Start with one chunk so the schema and extraction quality are easy to inspect:

```bash
python -m graph.cli data/processed/CH0.chunks.json \
  --output data/extractions/CH0.knowledge.jsonl \
  --limit 1
```

Then resume the rest by omitting `--limit`:

```bash
python -m graph.cli data/processed/CH0.chunks.json \
  --output data/extractions/CH0.knowledge.jsonl
```

The extractor uses Ollama `qwen3.5-9b-32k` with a strict Pydantic JSON schema and
model thinking disabled for practical indexing speed. Every JSONL record contains:

- source chunk/document IDs, source file, pages, and section path;
- the parent note ID when the input is a Docling retrieval segment;
- entities with a stable normalized ID, human-readable name, type, and description;
- relationships with stable source/target IDs, a normalized relation label, and
  grounded evidence.

Successful records are flushed after every chunk. If a run stops, the default
resume mode skips completed chunk IDs. Use `--no-resume` only when intentionally
rebuilding the output file.

## 6. Resolve entity aliases

```bash
python -m graph.resolve_cli \
  data/extractions/CH0.knowledge.jsonl \
  data/extractions/CH0.resolved.jsonl \
  --aliases config/entity_aliases.json
```

Resolution applies explicit project aliases such as `VAE` and `Variational AEs`
to the canonical `Variational Autoencoder`. It also permits automatic acronym
merges only when exactly one type-compatible expansion exists. Ambiguous
acronyms are reported and left separate.

## 7. Insert into Neo4j

```bash
python -m storage.cli insert data/extractions/CH0.resolved.jsonl \
  --notes data/extractions/CH0.generated-notes.jsonl \
  --replace-documents
python -m storage.cli stats
```

Insertion is idempotent. The loader creates uniqueness constraints and upserts:

```text
(DataSource)-[:HAS_DOCUMENT]->(Document)
(Document)-[:CONTAINS]->(Note)-[:HAS_SEGMENT]->(RetrievalSegment)
(RetrievalSegment)-[:MENTIONS]->(Entity)
(Entity)-[:RELATED {relation, evidence, chunk_id, pages}]->(Entity)
(Note)-[:NEXT]->(Note)
```

`RetrievalSegment` nodes also retain the compatibility label `Chunk`, so the
existing hybrid retriever continues to work while Neo4j Browser presents the
domain schema above. Generated note content is stored on each `Note` as title,
summary, provenance properties, and validated `content_json`.

The semantic label such as `USES`, `INSTRUCTS`, or `BASED_ON` is stored in the
`relation` property. Keeping one physical `RELATED` edge type makes ingestion and
bounded traversal predictable while retaining the extracted relationship meaning.

## 8. Run hybrid retrieval

```bash
python -m retrieval.cli \
  "Who teaches Deep Generative Models and where is the class?" \
  --collection ece1508_course_materials \
  --vector-results 3 \
  --graph-hops 1
```

The retriever performs these operations:

1. Embed the question with the same Nomic model and versioned specification used
   during indexing.
2. Retrieve the closest source chunks from ChromaDB.
3. Use the returned chunk IDs to find their `MENTIONS` entities in Neo4j.
4. Expand those entities over one or two `RELATED` hops.
5. Rerank graph facts using vector rank, graph distance, lexical query relevance,
   and evidence quality.
6. Return chunk text, cosine distances, graph relationships, score components,
   evidence, and PDF page provenance as JSON.

Use `--graph-hops 2` only for questions that genuinely need multi-hop context;
one hop is faster and usually produces less noise. Add `--output path.json` to
save a retrieval result.

## 9. Generate grounded answers

```bash
python -m generation.cli \
  "What operation connects self-attention with masked decoding to context-aware language models, and how?" \
  --mode hybrid \
  --collection ece1508_course_materials \
  --graph-hops 2 \
  --output data/retrieval/grounded-answer.json
```

The generator sends only the selected chunks and reranked graph facts to local
`qwen3.5-9b-32k`. It requires page citations, supports an explicit
insufficient-evidence response, and validates every returned filename, chunk ID,
and page against the actual context. Valid inline citations are recovered when
the model omits the structured citation array.

Use `--mode vector` with the same question to run the vector-only baseline.

## 10. Evaluate vector RAG against GraphRAG

The benchmark contains direct factual, semantic, single-hop, and genuine
cross-chunk multi-hop questions:

```bash
python -m evaluation.cli \
  --collection ece1508_course_materials \
  --per-category 1
```

Remove `--per-category 1` to run all questions. The runner measures judged
accuracy and faithfulness, vector recall, graph-expanded source recall, required
term recall, token F1, citation validity, latency, and context size. It writes:

- `data/evaluation/evaluation_report.json`
- `data/evaluation/evaluation_metrics.csv`

The local LLM judge sees only the reference answer and retrieved context. Use
`--no-judge` for deterministic proxy metrics when a faster run is preferable.

The latest four-question smoke benchmark, with one question per category, gave:

| Metric | Vector RAG | Hybrid GraphRAG |
|---|---:|---:|
| Judged accuracy | 1.000 | 1.000 |
| Judged faithfulness | 1.000 | 1.000 |
| Expanded source recall | 0.875 | 1.000 |
| Citation validity | 1.000 | 1.000 |
| Mean latency | 6.90 s | 21.31 s |
| Mean context size | 877 tokens | 1,570 tokens |

The multi-hop question is the differentiator: vector search retrieved one of two
gold chunks, while graph expansion recovered the second. This is only a smoke
benchmark; draw project conclusions after running and reviewing the full question
set.

### Controlled CH4-CH5 retrieval experiment

To isolate the RAG comparison from OCR/VLM differences, reuse the eight preserved
Architecture2 Docling block manifests and apply Architecture1's section-aware
chunking. This creates a separate 126-chunk collection and does not modify either
architecture's existing index:

```bash
python -m evaluation.architecture1_prepare
python -m evaluation.architecture1_retrieval
```

The second command evaluates the 36 answerable reviewed questions. Since the two
architectures have different retrieval IDs, relevance is bridged using the source
file and page provenance of each reviewed Architecture2 gold concept. The report
is written to `output/architecture1/retrieval_evaluation.json`.

On the eight-PDF corpus, controlled Nomic Architecture1 obtained Precision@5
0.350, provenance Recall@5 0.860, MRR@5 0.850, and HitRate@5 0.944. A read-only
before/after audit of the original BGE model on exactly the same chunks obtained
0.328, 0.875, 0.806, and 0.972 respectively. Nomic therefore improves early
ranking and precision but is not an overall recall upgrade; it is selected to
control the embedding variable across architectures.

## Why keep both databases?

ChromaDB answers semantic-similarity questions over source chunks. Neo4j answers
explicit connection and multi-hop questions over extracted entities. Both retain
the same chunk IDs, so every graph fact can be traced to source text and PDF pages.

## Remaining project work

The local parsing, note generation, indexing, retrieval, grounded answer, and
evaluation stages are implemented. Before application work, useful RAG-focused
next stages are:

1. Expand and review the alias dictionary, then add embedding- or LLM-assisted
   candidate generation with human approval for ambiguous aliases.
2. Tune reranking weights on a larger held-out question set or replace the lexical
   relevance component with a cross-encoder.
3. Grow the benchmark and manually audit judge scores and citations.
4. Compare standard and VLM parsing quality on a held-out multimodal document set.
5. Evaluate generated-note faithfulness, segment citations, and pedagogical value.

API and user-interface work is intentionally deferred until these RAG quality
checks are complete.

## Tests

```bash
python -m pytest -q
ruff check .
```
