# Knowledge-Graph RAG backend

This backend exposes the existing ingestion and RAG modules through FastAPI. Long-running
indexing work is submitted to a Redis Queue (RQ) worker instead of being executed inside an
HTTP request.

## Architecture

```text
Frontend --multipart upload--> FastAPI --enqueue--> Redis --dequeue--> one RQ worker
                              |                                   |
                              |<-- job status / SSE progress -----|
                                                                  |
            Docling ingest -> extraction -> entity resolution ----+
                        -> Chroma synchronization -> Neo4j synchronization
```

The worker count is intentionally one. Entity resolution, Chroma synchronization, and Neo4j
synchronization treat the complete extractor output as the corpus source of truth, so two
indexing jobs must not rebuild those stores concurrently.

## Docker setup

Docker Compose runs FastAPI, one worker, Redis, and Neo4j. Ollama should normally run on the
host so its native GPU acceleration remains available. The base Compose file is a portable,
CPU-only configuration for Docling. An additional Compose file replaces only the worker's
PyTorch build with an NVIDIA CUDA build.

1. Install and start Docker Desktop and Ollama.
2. Install the models used by the existing pipeline. The generation model is your local,
   deterministic 32K Qwen build; `nomic-embed-text` remains the vector embedding model:

   ```bash
   ollama list  # should include qwen3.5-9b-32k:latest
   ollama pull nomic-embed-text
   ```

3. Create the local Compose environment file:

   ```bash
   cp backend/.env.example backend/.env
   ```

   Change `NEO4J_PASSWORD`. Do not commit `backend/.env`.

4. Choose the command for the machine and run it from the repository root.

   macOS, Windows without a supported NVIDIA GPU, and CPU-only Linux:

   ```bash
   docker compose -f backend/compose.yaml up --build -d
   ```

   Windows with an NVIDIA GPU through Docker Desktop's WSL2 backend, or NVIDIA Linux:

   ```bash
   docker compose -f backend/compose.yaml -f backend/compose.nvidia.yaml up --build -d
   ```

   The NVIDIA configuration defaults to the matching PyTorch 2.7.1 CUDA 12.6 wheels and grants
   the worker access to all NVIDIA GPUs. The API remains on the smaller CPU image because it does
   not execute the indexing pipeline. The NVIDIA worker performs a startup check and exits with a
   clear error instead of silently processing Docling on the CPU when CUDA is unavailable.

   | Host | Compose files | Docling | Host Ollama/Qwen |
   |---|---|---|---|
   | Apple Silicon macOS | `compose.yaml` | CPU | Metal GPU |
   | Windows + WSL2 + NVIDIA | base + `compose.nvidia.yaml` | CUDA GPU | NVIDIA GPU |
   | NVIDIA Linux | base + `compose.nvidia.yaml` | CUDA GPU | NVIDIA GPU |
   | Other/CPU-only systems | `compose.yaml` | CPU | Hardware-dependent |

### Apple Silicon: Docker services with a native MLX worker

Docker Desktop cannot expose the Mac GPU to a Linux worker container. Keep FastAPI, Redis, and
Neo4j in Docker, but run the single RQ worker natively so Granite-Docling uses its Apple Silicon
MLX model. The macOS overlay bind-mounts `uploads/` and `output/` for both environments and keeps
the container worker behind a disabled profile.

Use the existing `ece1508` Conda environment (Python 3.10) for both the native worker and the
evaluation tools:

```bash
conda activate ece1508
python -m pip install -r backend/requirements-evaluation.txt
python -m pip install -r backend/requirements-dev.txt  # test/lint tools
cp backend/.env.native.example backend/.env.native
```

`requirements-evaluation.txt` includes the native macOS worker requirements, so this keeps
Docling/MLX and Ragas in one environment. A project-local `.venv` remains a valid isolated
alternative for another machine; create it with Python 3.10-3.12 and install the same requirement
files. Do not activate `.venv` and `ece1508` at the same time.

Set the same `NEO4J_PASSWORD` in `backend/.env` and `backend/.env.native`. Start the Docker
services and their dependencies:

```bash
docker compose \
  --env-file backend/.env \
  -f backend/compose.yaml \
  -f backend/compose.macos-native.yaml \
  up --build -d api redis neo4j
```

Then start the native worker from a second terminal with the environment activated:

```bash
python scripts/run_native_worker.py
```

The launcher defaults to `granite-docling-mlx`, local Redis/Neo4j/Ollama endpoints, and the
host-side `uploads/` and `output/` directories. It uses RQ's in-process `SimpleWorker` because
the default fork-based worker is unsafe with initialized macOS Objective-C/Metal frameworks
(and RQ 2.10's spawn worker is incompatible with redis-py 8 connection state). Run exactly one
native worker. The first run downloads the MLX model into the normal Hugging Face cache. Submit
the eight prepared PDFs together:

```bash
curl -X POST http://localhost:8000/api/v1/indexing-jobs \
  -F "files=@data/CH4_Sec1.pdf" \
  -F "files=@data/CH4_Sec2.pdf" \
  -F "files=@data/CH4_Sec3.pdf" \
  -F "files=@data/CH4_Sec4.pdf" \
  -F "files=@data/CH5_Sec1.pdf" \
  -F "files=@data/CH5_Sec2.pdf" \
  -F "files=@data/CH5_Sec3.pdf" \
  -F "files=@data/CH5_Sec4.pdf"
```

Do not start the `docker-worker` profile simultaneously. Corpus-wide entity, Chroma, and Neo4j
synchronization is intentionally serialized by one worker.

   The NVIDIA configuration requires a supported NVIDIA GPU and driver. Windows must use Docker
   Desktop's WSL2 backend; Linux must have the NVIDIA Container Toolkit configured. Confirm GPU
   passthrough before starting this stack:

   ```bash
   docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi
   ```

5. Open the generated API documentation:

   - Swagger UI: <http://localhost:8000/docs>
   - ReDoc: <http://localhost:8000/redoc>
   - Neo4j Browser: <http://localhost:7474>

The first indexing job can be much slower because Docling and the default entity-resolution
embedding model download their model weights into the `model-cache` volume.

Verify the Docling accelerator after startup:

```bash
docker compose -f backend/compose.yaml exec worker python -c \
  "import os, torch; print(os.environ['DOCLING_DEVICE']); print(torch.cuda.is_available())"
```

The base configuration prints `cpu` and `False`. The NVIDIA configuration should print `cuda`
and `True`. To verify the separately hosted Qwen allocation, run `ollama ps` on the host and
inspect its `PROCESSOR` column.

Stop the stack without deleting its named volumes:

```bash
docker compose -f backend/compose.yaml down
```

If the NVIDIA overlay was used, include it when stopping the stack:

```bash
docker compose -f backend/compose.yaml -f backend/compose.nvidia.yaml down
```

Add `--volumes` only when you intentionally want to delete Redis jobs, uploads, model caches,
the Chroma index, and Neo4j data.

## API workflow

### 1. Upload files and create an indexing job

`POST /api/v1/indexing-jobs` accepts one or more multipart fields named `files`. Supported
extensions are `.pdf`, `.png`, `.jpg`, `.jpeg`, and `.heic`. The defaults allow 10 files per
job and 50 MiB per file.

```bash
curl -X POST http://localhost:8000/api/v1/indexing-jobs \
  -F "files=@/path/to/lecture-01.pdf" \
  -F "files=@/path/to/lecture-02.pdf"
```

The API saves the uploads, enqueues the pipeline, and immediately returns `202 Accepted`:

```json
{
  "job_id": "d8872955-c58e-47be-bf66-12897c19b7d2",
  "status": "queued",
  "files": [
    {"filename": "lecture-01.pdf", "size_bytes": 1048576},
    {"filename": "lecture-02.pdf", "size_bytes": 2097152}
  ],
  "status_url": "/api/v1/indexing-jobs/d8872955-c58e-47be-bf66-12897c19b7d2",
  "events_url": "/api/v1/indexing-jobs/d8872955-c58e-47be-bf66-12897c19b7d2/events"
}
```

Identical document content is idempotent because the existing ingestion pipeline derives the
document ID from its SHA-256 hash.

### 2. Poll job status

```bash
curl http://localhost:8000/api/v1/indexing-jobs/JOB_ID
```

Domain statuses are `queued`, `running`, `succeeded`, `partial`, `failed`, and `canceled`.
While running, `stage` is one of `ingesting`, `extracting`, `resolving_entities`,
`indexing_vectorstore`, or `indexing_graph`.

`partial` means usable data was stored but at least one file, model judgment, embedding, or
database write reported a problem. The final `result.issues` array explains those problems.

### 3. Subscribe to progress with SSE (optional)

Polling is sufficient for the first frontend implementation. For live progress, browsers can
subscribe to the job's one-way Server-Sent Events endpoint:

```javascript
const events = new EventSource(
  `http://localhost:8000/api/v1/indexing-jobs/${jobId}/events`,
);

events.addEventListener("progress", (event) => {
  const progress = JSON.parse(event.data);
  console.log(progress.stage, progress.message);

  if (["succeeded", "partial", "failed", "canceled"].includes(progress.status)) {
    events.close();
  }
});
```

The durable status endpoint remains the source of truth. SSE is only a delivery convenience.

### 4. Ask a question

```bash
curl -X POST http://localhost:8000/api/v1/questions \
  -H "Content-Type: application/json" \
  -d '{"question":"What is a variational autoencoder?","n_results":5,"use_graph":true}'
```

The response uses the existing `RagAnswer` schema and includes citations. Questions return
`409 Conflict` while an indexing job is queued or running so clients do not observe a partially
synchronized corpus.

Set `"use_graph": false` for the vector-only baseline. Evaluation clients can also set
`"include_trace": true` to receive ordered vector and graph contexts plus retrieval, graph,
generation, and total latency. `"max_graph_results"` controls graph additions and defaults to
five. Trace context contains source-note text and should not be exposed to untrusted clients.

The response includes `used_source_ids`, a validated subset of concept IDs that the generator
reports it actually used. The existing `citations` array remains the complete retrieved-source
set for backward compatibility.

## Ragas evaluation

After indexing, create the reviewed benchmark described in `evaluation/README.md`, then collect
paired vector/hybrid traces and score them:

```bash
python -m evaluation.experiment --variants vector hybrid
export RAGAS_JUDGE_MODEL=your-independent-judge-model
python -m evaluation.score_with_ragas
```

Raw traces, deterministic gold-ID retrieval metrics, Ragas scores, CSV output, and summaries are
checkpointed under `output/evaluation/`.

## Health checks

```text
GET /health/live   process is running
GET /health/ready  API can reach Redis and accept jobs
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Redis/RQ connection |
| `RAG_QUEUE_NAME` | `indexing` | RQ queue name |
| `RAG_UPLOAD_DIR` | `<repo>/uploads` | Durable uploaded files |
| `RAG_OUTPUT_DIR` | `<repo>/output` | Pipeline manifests and Chroma data |
| `RAG_ALLOWED_ORIGINS` | localhost ports 3000 and 5173 | Browser CORS origins |
| `RAG_MAX_FILES` | `10` | Maximum files per job |
| `RAG_MAX_UPLOAD_BYTES` | `52428800` | Per-file byte limit |
| `RAG_JOB_TIMEOUT_SECONDS` | `14400` | Maximum indexing runtime |
| `RAG_GENERATION_MODEL` | `qwen3.5-9b-32k:latest` in Docker | Ollama model for extraction, entity judgments, optional VLM ingestion, and answers |
| `OLLAMA_HOST` | `http://localhost:11434` outside Docker | Ollama endpoint |
| `INGEST_VLM_BACKEND` | `granite-docling` | Docling VLM backend; native Mac worker uses `granite-docling-mlx` |
| `DOCLING_DEVICE` | `cpu`, or `cuda` in the NVIDIA overlay | Docling/PyTorch accelerator |
| `NVIDIA_PYTORCH_INDEX_URL` | PyTorch CUDA 12.6 index | CUDA wheel source used by the NVIDIA overlay |
| `NEO4J_URI` | `bolt://localhost:7687` outside Docker | Neo4j endpoint |

## Running without Docker

Use Python 3.10, install `backend/requirements.txt`, and start Redis, Neo4j, and Ollama first.
Then run these in separate terminals from the repository root:

```bash
uvicorn backend.main:app --reload
rq worker --url redis://localhost:6379/0 indexing
```

Runtime files are written under `uploads/` and `output/`; both are ignored by Git.

## Current security scope

This initial backend has no authentication or authorization and validates uploads primarily by
extension and size. Run it only on a trusted local or course-development network. Add user
authentication, authorization, rate limiting, and content-type or malware inspection before
exposing it to the public internet.
