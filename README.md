# Project: Zettelkasten Knowledge App

An entirely local document-to-knowledge application that turns PDFs and images into linked,
source-grounded concept notes. Users can upload course material, explore the resulting knowledge
graph, inspect each note beside its source pages, and ask questions with citations.

![Frontend demo showing document upload, graph exploration, note viewing, and question answering](pictures/frontend_demo.gif)

## What the application does

- Recognizes text, tables, figures, and document structure with Docling and Granite-Docling.
- Uses a local Qwen model to draft atomic notes and resolve related notes into shared entities.
- Stores semantic vectors in Chroma and entity relationships in Neo4j.
- Answers questions by combining vector retrieval with bounded graph expansion.
- Preserves page-level provenance so answers and notes can be checked against their source.
- Runs model inference and application storage locally; source documents are not sent to an
  external inference API.

The application at the repository root is **Architecture 2**. The isolated Architecture 1
implementation is retained under [`eval/architecture1`](eval/architecture1) only for evaluation
and reproducibility.

## System architecture

```mermaid
flowchart LR
    UI["React frontend"] --> API["FastAPI"]
    API --> Queue["Redis job queue"]
    Queue --> Worker["RQ indexing worker"]
    Worker --> Ingest["Docling + Granite-Docling"]
    Ingest --> Extract["Qwen concept-note extraction"]
    Extract --> Resolve["MiniLM blocking + Qwen entity resolution"]
    Resolve --> Chroma["Chroma + nomic-embed-text"]
    Resolve --> Neo4j["Neo4j entity graph"]
    API --> RAG["Qwen grounded generation"]
    Chroma --> RAG
    Neo4j --> RAG
```

There are two application paths:

1. **Indexing:** FastAPI saves an upload and places a job in Redis. A single RQ worker runs
   ingestion, concept-note extraction, entity resolution, Chroma synchronization, and Neo4j
   synchronization in order. Serial processing prevents concurrent corpus-wide rebuilds.
2. **RAG:** Chroma retrieves semantically relevant concept notes. Neo4j then adds related notes
   through the resolved entity graph, when available. Qwen generates the grounded answer and the
   API returns the supporting citations.

`output/extractor/*.json` is the corpus source of truth. Neo4j, Chroma, and the resolved-entity
manifest are derived and rebuildable. With Docker Compose, these files live in the persistent
`output` volume rather than the host repository's `output/` directory.

## Main components

| Component | Role |
|---|---|
| `front_end/` | React, TypeScript, Vite, and Tailwind interface for uploads, graph exploration, notes, and Q&A |
| `backend/` | FastAPI endpoints, Redis/RQ job orchestration, health checks, and Docker configuration |
| `ingest/` | Docling VLM parsing with page and bounding-box provenance; Granite-Docling is the default |
| `extractor/` | Qwen-based section-to-concept-note generation, with targeted figure description when needed |
| `entity_resolution/` | MiniLM similarity blocking followed by Qwen pair judgments and entity clustering |
| `vectorstore/` | Persistent Chroma index using Ollama `nomic-embed-text` embeddings |
| `graphdb/` | Rebuildable Neo4j entity/concept graph |
| `rag/` | Vector retrieval, best-effort graph expansion, grounded Qwen generation, and citations |
| `eval/` | RAGAS, clustering, scalability, RAG, and architecture-comparison experiments |

## Requirements

The recommended setup uses Docker for the Python services and databases, and runs Ollama and the
frontend on the host.

- Docker Desktop with Docker Compose v2
- [Ollama](https://ollama.com/) running on the host
- Node.js 22 and pnpm 10 for the frontend (newer versions currently work as well)
- Sufficient disk space for Docker images and local model weights

Host Python is not required for the Docker workflow. Running the backend directly requires
Python 3.10 and the packages in `backend/requirements.txt`.

## Quick start

Run all commands from the repository root unless a step says otherwise.

### 1. Install the local models

The production stack expects the exact generation-model tag below. The included Modelfile creates
the deterministic 32K-context Qwen build used by the project.

```bash
ollama create qwen3.5-9b-32k -f eval/architecture1/Modelfile.qwen3.5-9b-32k
ollama pull nomic-embed-text
ollama list
```

`ollama list` should include `qwen3.5-9b-32k:latest` and `nomic-embed-text:latest`. Keep Ollama
running while indexing documents or asking questions.

### 2. Configure the backend

Copy the safe template and choose a Neo4j password:

```bash
cp backend/.env.example backend/.env
```

`backend/.env` is ignored by Git. Its default origins include the frontend's port `8443`; preserve
that origin if you edit `RAG_ALLOWED_ORIGINS`.

### 3. Start the backend

For macOS, Windows without NVIDIA container support, and CPU-only Linux:

```bash
docker compose --env-file backend/.env -f backend/compose.yaml up --build -d
```

For Windows using Docker Desktop's WSL2 backend with a supported NVIDIA GPU, or NVIDIA Linux:

```bash
docker compose --env-file backend/.env -f backend/compose.yaml -f backend/compose.nvidia.yaml up --build -d
```

The base configuration runs Docling on CPU. The NVIDIA overlay runs Docling in the worker with
CUDA. In both cases Ollama remains on the host, allowing it to use the host's available GPU
acceleration (Metal on Apple Silicon or NVIDIA where supported).

Confirm that the API and its Redis queue are ready:

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

Useful service pages:

- Application API: <http://localhost:8000/docs>
- Neo4j Browser: <http://localhost:7474> (username `neo4j`)

The first indexing job is slower because Docling and MiniLM model weights are downloaded into a
persistent model-cache volume.

### 4. Start the frontend

Create `front_end/.env.local` with the real backend URL:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api
```

Then start Vite:

```bash
cd front_end
pnpm install --frozen-lockfile
pnpm dev
```

Open <http://localhost:8443>. Use **Upload Note** to index a PDF or image, follow the job progress,
then explore **Knowledge Graph**, open a note, or ask the **Graph AI** a question. Supported uploads
are PDF, PNG, JPG, JPEG, and HEIC, with defaults of 10 files per job and 50 MiB per file.

If `VITE_API_BASE_URL` is omitted, the frontend intentionally uses its in-browser mock backend.
This is useful for UI demonstrations but does not persist uploads or query the real corpus.

## Service operations

View logs:

```bash
docker compose --env-file backend/.env -f backend/compose.yaml logs -f api worker
```

Stop the CPU/base stack while preserving all named volumes:

```bash
docker compose --env-file backend/.env -f backend/compose.yaml down
```

If the NVIDIA overlay was used, include both Compose files when viewing logs, recreating services,
or stopping the stack. Do not add `--volumes` unless you intentionally want to delete uploads,
jobs, model caches, extracted notes, the Chroma index, and Neo4j data.

For direct API examples, job-state details, and non-Docker operation, see
[`backend/README.md`](backend/README.md). Frontend scripts and mock-mode details are documented in
[`front_end/README.md`](front_end/README.md).

## Verification and development

Validate the Compose configuration:

```bash
docker compose --env-file backend/.env -f backend/compose.yaml config --quiet
```

Run the backend tests from a Python 3.10 development environment:

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
python -m pytest backend/tests
```

Type-check and build the frontend:

```bash
cd front_end
pnpm exec tsc --noEmit
pnpm build
```

A pipeline-only CLI also exists for development outside the web application:

```bash
scripts/run.ps1 scripts/run_pipeline.py path/to/document.pdf
```

The wrapper is intended for PowerShell and an existing Python/`uv` environment. The Dockerized
web application is the cross-platform path recommended for normal use.

## Troubleshooting

- **The UI shows sample data:** `front_end/.env.local` is missing or
  `VITE_USE_MOCK_API=true`. Set `VITE_API_BASE_URL` and restart Vite.
- **The browser reports a CORS error:** ensure `http://localhost:8443` remains in
  `RAG_ALLOWED_ORIGINS`, then recreate the API container so it receives the new environment.
- **Neo4j reports `Unauthorized`:** a password change does not update an already initialized
  Neo4j volume. Reuse the original password or intentionally recreate only the Neo4j volume and
  rebuild the derived graph.
- **The graph is empty:** index at least one document. A `404` from
  `/api/v1/resolved-entities` means that no resolved corpus exists yet and is handled by the UI.
- **Questions fail while indexing:** the API returns `409 Conflict` until the queued or running
  indexing job finishes, preventing queries against partially synchronized stores.
- **The first job appears stalled:** inspect worker logs; first-run model downloads and CPU-only
  Docling processing can take substantial time.

## Data privacy and security scope

Document parsing, embeddings, LLM inference, databases, and the web application run locally after
the required images and model weights have been downloaded. The current backend has no user
authentication or authorization, so it should remain on a trusted local or course-development
network and should not be exposed directly to the public internet.

## Repository layout

```text
backend/             FastAPI, Redis/RQ integration, Docker, and API tests
front_end/           React/Vite user interface
ingest/              Docling document recognition
extractor/           atomic concept-note extraction
entity_resolution/   cross-document entity resolution
vectorstore/         Chroma semantic index
graphdb/             Neo4j materialization
rag/                 hybrid retrieval and grounded generation
scripts/             standalone pipeline runner
eval/                numerical experiments and Architecture 1 reference
pictures/            README and application media
output/              local non-Docker runtime artifacts (Git-ignored)
uploads/             local non-Docker uploads (Git-ignored)
```

Evaluation inputs, outputs, and reproduction instructions are organized in
[`eval/README.md`](eval/README.md).
