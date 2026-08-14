# Architecture 1 backend

This backend gives Architecture 1 the same operational surface used by Architecture 2:

- asynchronous multipart PDF indexing through Redis/RQ;
- durable job status and Server-Sent Events progress;
- one serialized indexing worker;
- one question endpoint with `use_graph` and evaluation tracing;
- Docker CPU and native macOS worker options.

Its data is deliberately isolated under `output/architecture1/backend` and in separate Docker
volumes. The API uses port `8001`, Redis host port `6380`, and Neo4j host ports `7475`/`7688`, so
it can run alongside Architecture 2.

## Pipeline

```text
PDF upload -> Docling parse -> parent/child chunking
           -> grounded study notes (optional)
           -> Qwen graph extraction -> conservative entity resolution
           -> Nomic Chroma index + Architecture 1 Neo4j graph

Question -> Nomic vector retrieval -> use_graph?
         -> optional Neo4j 1-2 hop expansion -> grounded Qwen answer + trace
```

Exactly one worker should process this corpus. The corpus-wide resolution and graph/vector
synchronization stages must not race one another.

## Start with Docker (CPU worker)

```bash
cp backend/.env.example backend/.env
# Set NEO4J_PASSWORD in backend/.env.
docker compose --env-file backend/.env -f backend/compose.yaml up --build -d
```

Ollama stays on the host. Before indexing, confirm that both controlled models exist:

```bash
ollama list
# nomic-embed-text:latest and qwen3.5-9b-32k:latest should be present
```

Swagger is available at <http://localhost:8001/docs> and the isolated Neo4j Browser at
<http://localhost:7475>.

For Neo4j Browser, connect to `bolt://localhost:7688` (or
`neo4j://localhost:7688`), use username `neo4j`, and use the
`NEO4J_PASSWORD` value from `backend/.env`. Architecture 1 deliberately does
not use the default/Architecture 2 ports `7474` and `7687`.

## Apple Silicon native worker

Docker cannot expose Metal/MLX to its Linux worker. Keep API, Redis, and Neo4j in Docker, but run
the worker in the existing `ece1508` Conda environment:

```bash
conda activate ece1508
python -m pip install -r backend/requirements-macos.txt
cp backend/.env.native.example backend/.env.native
# Set the same NEO4J_PASSWORD in backend/.env and backend/.env.native.

docker compose --env-file backend/.env \
  -f backend/compose.yaml \
  -f backend/compose.macos-native.yaml \
  up --build -d api redis neo4j

python scripts/run_architecture1_worker.py
```

The launcher uses RQ `SimpleWorker`; it does not fork after initializing macOS Objective-C/Metal
libraries. The native example selects Docling VLM + MLX. For born-digital PDFs, setting
`RAG_DOCLING_PIPELINE=standard` is usually faster and avoids a VLM without sacrificing text
extraction.

## Index PDFs

```bash
curl -X POST http://localhost:8001/api/v1/indexing-jobs \
  -F "files=@data/CH4_Sec1.pdf" \
  -F "files=@data/CH4_Sec2.pdf"
```

The `202` response contains `job_id`, `status_url`, and `events_url`.

```bash
curl -s http://localhost:8001/api/v1/indexing-jobs/JOB_ID | jq
curl -N http://localhost:8001/api/v1/indexing-jobs/JOB_ID/events
```

Stages are `parsing`, `chunking`, `generating_notes`, `extracting_graph`,
`resolving_entities`, `indexing_vectorstore`, and `indexing_graph`. Set
`RAG_GENERATE_NOTES=false` to omit user-facing study-note generation when an experiment only
needs RAG retrieval and graph facts.

## Test vector and hybrid RAG

Vector only:

```bash
curl -s -X POST http://localhost:8001/api/v1/questions \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is a variational autoencoder?","n_results":5,"use_graph":false,"include_trace":true}' \
  | jq
```

Hybrid uses the same endpoint with `"use_graph":true`. Queries return `409` while an indexing
job is active so evaluation cannot observe a half-synchronized corpus. Trace output includes
ordered vector chunks, graph facts, source IDs, provenance, retrieval settings, and latency.

## Collect paired evaluation traces

The collector accepts either the Architecture 1 question fields (`question`,
`reference_answer`) or the Ragas fields (`user_input`, `reference`):

```bash
python -m evaluation.architecture1_backend_experiment \
  --questions evaluation/questions.jsonl \
  --variants vector hybrid \
  --n-results 5 \
  --max-graph-results 5
```

The tracked `evaluation/questions.jsonl` is the same reviewed 40-question CH4–CH5
set used by Architecture 2 (36 answerable and 4 unanswerable questions). Architecture
2 concept IDs are retained as audit provenance; Architecture 1 retrieval should be
compared with source-file/page overlap because its chunk IDs are intentionally different.

It writes resumable Ragas-ready rows to
`output/architecture1/backend/evaluation/raw_results.jsonl` plus a latency/status summary.

After trace collection completes, score the same rows with the independent
Gemma judge:

```bash
python -m evaluation.score_architecture1_with_ragas \
  --metrics faithfulness factual_correctness context_precision context_recall \
  --judge-model gemma3:4b
```

For a judge row that reaches its output limit, rerun only that row with
`--question-id`, `--variant`, and a larger `--max-tokens` value instead of
discarding the completed evaluation.

## Safety scope

This course backend has no authentication, authorization, rate limiting, MIME inspection, or
malware scanning. Use it only on a trusted local machine/network.
