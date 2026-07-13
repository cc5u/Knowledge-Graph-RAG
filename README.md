# Knowledge-Graph RAG

Local indexing pipeline for course PDFs. The current implementation stops before
Neo4j and produces two independent, provenance-preserving outputs from the same
chunks:

```text
PDF -> parsed pages/blocks -> stable chunks
                              |-> BGE embeddings -> persistent ChromaDB
                              `-> qwen3 extraction -> graph-ready JSONL
```

## Setup

The Conda environment is named `ece1508`:

```bash
conda env update -n ece1508 -f environment.yml
conda activate ece1508
```

Install and start Ollama separately, then make sure the extraction model exists:

```bash
ollama pull qwen3:8b
python scripts/check_ollama.py
```

The first embedding run downloads `BAAI/bge-small-en-v1.5` from Hugging Face.
After that, both embedding generation and knowledge extraction run locally.

## 1. Parse a PDF

```bash
python -m parser.cli data/raw/CH0.pdf
```

Outputs:

- `data/processed/CH0.parsed.json`: pages, blocks, headings, page provenance
- `data/processed/CH0.parsed.md`: human-readable inspection copy

## 2. Create chunks

```bash
python -m chunker.cli data/processed/CH0.parsed.json \
  --max-tokens 350 \
  --min-tokens 80
```

Outputs:

- `data/processed/CH0.chunks.json`: machine-readable embedding/extraction input
- `data/processed/CH0.chunks.md`: human-readable chunk boundaries

Each chunk has a deterministic ID, document ID, page numbers, section path, and
original block references. The token count is a whitespace estimate used only for
chunk sizing; it is not a model-specific tokenizer count.

## 3. Embed and store in ChromaDB

```bash
python -m embeddings.cli index data/processed/CH0.chunks.json \
  --collection ece1508_course_materials
```

This encodes chunk text with `BAAI/bge-small-en-v1.5`, L2-normalizes the vectors,
and idempotently upserts them into the persistent database at `data/chroma/`.
Running the same command again updates the same chunk IDs instead of creating
duplicates.

Run a similarity-search smoke test:

```bash
python -m embeddings.cli query "What is a generative model?" \
  --collection ece1508_course_materials \
  --results 3
```

The response contains the matched chunk text, cosine distance, document ID,
source file, pages, and section path. This command is for verifying the index;
the actual RAG retriever can be designed later.

## 4. Extract graph-ready knowledge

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

The extractor uses Ollama `qwen3:8b` with a strict Pydantic JSON schema and model
thinking disabled for practical indexing speed. Every JSONL record contains:

- source chunk/document IDs, source file, pages, and section path;
- entities with a stable normalized ID, human-readable name, type, and description;
- relationships with stable source/target IDs, a normalized relation label, and
  grounded evidence.

Successful records are flushed after every chunk. If a run stops, the default
resume mode skips completed chunk IDs. Use `--no-resume` only when intentionally
rebuilding the output file.

## Why keep both outputs?

ChromaDB answers semantic-similarity questions over source chunks. The later
Neo4j stage will answer explicit connection and multi-hop questions over extracted
entities. Both stores retain the same chunk provenance, which will let a future
hybrid retriever trace graph facts back to the original PDF pages.

Neo4j insertion, entity resolution across documents, retrieval, reranking, and
answer generation are intentionally not implemented yet.

## Tests

```bash
python -m pytest -q
ruff check .
```
