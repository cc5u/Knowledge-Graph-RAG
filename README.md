# Knowledge-Graph RAG

Local GraphRAG indexing and hybrid retrieval pipeline for course PDFs. It creates
two provenance-preserving indexes from the same chunks, then combines them at
query time:

```text
PDF -> parsed pages/blocks -> stable chunks
                              |-> BGE embeddings -> persistent ChromaDB
                              `-> qwen3 extraction -> Neo4j knowledge graph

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

Install and start Ollama separately, then make sure the extraction model exists:

```bash
ollama pull qwen3:8b
python scripts/check_ollama.py
```

The first embedding run downloads `BAAI/bge-small-en-v1.5` from Hugging Face.
After that, both embedding generation and knowledge extraction run locally.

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

## 5. Insert into Neo4j

```bash
python -m storage.cli insert data/extractions/CH0.knowledge.jsonl
python -m storage.cli stats
```

Insertion is idempotent. The loader creates uniqueness constraints and upserts:

```text
(Document)-[:CONTAINS]->(Chunk)-[:MENTIONS]->(Entity)
(Entity)-[:RELATED {relation, evidence, chunk_id, pages}]->(Entity)
```

The semantic label such as `USES`, `INSTRUCTS`, or `BASED_ON` is stored in the
`relation` property. Keeping one physical `RELATED` edge type makes ingestion and
bounded traversal predictable while retaining the extracted relationship meaning.

## 6. Run hybrid retrieval

```bash
python -m retrieval.cli \
  "Who teaches Deep Generative Models and where is the class?" \
  --collection ece1508_course_materials \
  --vector-results 3 \
  --graph-hops 1
```

The retriever performs these operations:

1. Embed the question with the same BGE model used during indexing.
2. Retrieve the closest source chunks from ChromaDB.
3. Use the returned chunk IDs to find their `MENTIONS` entities in Neo4j.
4. Expand those entities over one or two `RELATED` hops.
5. Return chunk text, cosine distances, graph relationships, evidence, and PDF
   page provenance as JSON.

Use `--graph-hops 2` only for questions that genuinely need multi-hop context;
one hop is faster and usually produces less noise. Add `--output path.json` to
save a retrieval result.

## Why keep both databases?

ChromaDB answers semantic-similarity questions over source chunks. Neo4j answers
explicit connection and multi-hop questions over extracted entities. Both retain
the same chunk IDs, so every graph fact can be traced to source text and PDF pages.

## Remaining project work

The indexing and retrieval foundation is complete. The main remaining stages are:

1. Entity resolution across chunks and documents, including aliases and ambiguous
   names.
2. Context ranking and pruning so graph expansion does not overwhelm the best
   source chunks.
3. Grounded answer generation with Ollama using only the retrieved context and
   explicit page citations.
4. Evaluation against vector-only RAG using single-hop and multi-hop question sets.
5. Optional API and UI work, including an Obsidian-like graph view.

## Tests

```bash
python -m pytest -q
ruff check .
```
