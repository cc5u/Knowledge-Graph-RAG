# Front-end ⇄ Back-end API contract

The front-end talks to exactly one place: `src/api/`. Nothing else in the app
knows a network exists.

```
src/api/
  types.ts             the shapes the UI renders
  ragManifest.ts       the back-end's own wire shapes + the projection onto types.ts
  backend.ts           the interface every page calls + which impl is active
  httpBackend.ts       real HTTP client (fetch + XHR for upload progress)
  mockBackend.ts       in-browser fake, used when no back-end is configured
  mockData.ts          seed content for the mock
  graphModel.ts        ApiGraph → colours, radii, force-directed layout
  GraphDataContext.tsx React state holding the current graph
  useUploadJob.ts      upload → poll → review, as one hook
```

The server is the FastAPI app in `../backend` (`backend/main.py`). Its
vocabulary — indexing jobs and an entity-resolution manifest — is *not* the
UI's vocabulary. `ragManifest.ts` is the only place the two are reconciled.

## Turning the back-end on

`.env.local` in this folder:

```
VITE_API_BASE_URL=http://localhost:8000/api
```

With that unset the app runs against `mockBackend` and behaves as the
hard-coded demo did. `VITE_USE_MOCK_API=true` forces the mock even when a URL
is set; `VITE_JOB_POLL_INTERVAL_MS` changes the poll cadence (default 1000 ms).

CORS is enforced server-side. The dev server's origin (`http://localhost:8443`)
must appear in `RAG_ALLOWED_ORIGINS` — it is in the default list in
`backend/config.py` and `backend/compose.yaml`.

## Endpoints

### 1. `POST /api/v1/indexing-jobs` — Upload Note page

`multipart/form-data` with a repeated `files` field. Nothing else: this service
indexes bytes and has no field for a title, categories, or manual connections,
so the Configure step's input is collected by the UI but not transmitted.

Server-side limits (mirrored in `src/api/config.ts` so the user hears about a
violation before the request goes out):

| limit | value | source |
|-------|-------|--------|
| files per job | 10 | `RAG_MAX_FILES` |
| bytes per file | 50 MB | `RAG_MAX_UPLOAD_BYTES` |
| extensions | `pdf png jpg jpeg heic` | `_SUPPORTED_EXTENSIONS` |

`202 Accepted`:

```json
{
  "job_id": "a6a86a13-f957-4a09-b81a-e349f875920d",
  "status": "queued",
  "files": [{ "filename": "CH6.pdf", "size_bytes": 47382901 }],
  "status_url": "/api/v1/indexing-jobs/a6a86a13-...",
  "events_url": "/api/v1/indexing-jobs/a6a86a13-.../events"
}
```

`httpBackend` stores `job_id` and exposes it as `jobId`.

### 2. `GET /api/v1/indexing-jobs/:job_id` — polled every second

```jsonc
{
  "job_id": "a6a86a13-...",
  "status": "running",          // queued | running | succeeded | partial | failed | canceled
  "stage": "ingesting",
  "message": "Ingesting 001-CH6.pdf (1/2).",
  "events": [ { "id": 1, "stage": "queued", "message": "...", "details": {} } ],
  "result": null,               // populated once the job is terminal
  "error": null
}
```

`events` accumulates one entry per stage. A single-file job that runs clean
ends with **9 events** — `queued`, `starting`, `ingesting` (converter load),
`ingesting` (the file), `extracting`, `resolving_entities`,
`indexing_vectorstore`, `indexing_graph`, `completed` — and
`result.status === "succeeded"`. Each extra file adds one `ingesting` event.

Mapped onto `ApiJobStatus` by `ragManifest.ts`:

| server | UI `stage` |
|--------|-----------|
| `queued`, `starting`, `ingesting` | `parsing` |
| `extracting`, `resolving_entities`, `indexing_vectorstore`, `indexing_graph` | `extracting` |
| status `succeeded` / `partial` | `done` |
| status `failed` / `canceled` | `error` |

`progress` is synthesized: each stage owns a slice of 0–100, and the ingestion
slice interpolates on the `{ current, total }` in the event's `details`.

There is no cancel endpoint. "Cancel Upload" abandons the poll client-side;
the worker keeps running.

`GET /api/v1/indexing-jobs/:job_id/events` is a Server-Sent Events stream
carrying the same events with no polling. Unused — the UI polls — but it is the
better transport if you revisit this.

### 3. `GET /api/v1/resolved-entities` — Knowledge Graph page

Returns `output/entity_resolution/resolved_entities.json` verbatim (the schema
is `EntityResolutionManifest` in `entity_resolution/schema.py`), or `404`
before anything has been indexed — which the client turns into an empty graph
rather than an error.

```jsonc
{
  "entities": [
    { "entity_id": "entity-066cbbda", "title": "Denoising as the Core of Diffusion",
      "tags": ["denoising", "diffusion process"],
      "member_concept_ids": ["9a20...-007-01"], "source_doc_ids": ["9a20..."] }
  ],
  "relations": [
    { "source_entity_id": "entity-066cbbda", "target_entity_id": "entity-2ce02af4",
      "relation_type": "related_to",
      "evidence_concept_ids": [["9a20...-007-00", "9a20...-007-01"]] }
  ]
}
```

`manifestToGraph` projects it onto `ApiGraph`. Three judgement calls live
there, all documented at the function:

- **Categories** are the 8 most frequent tags across the corpus; each entity
  takes its own most-frequent tag, and the long tail collapses into "Other".
  A 63-entity corpus routinely carries ~140 distinct tags, which no legend can
  show.
- **Node weight is relation count**, not `member_concept_ids.length` — the
  latter is 1 for almost every entity and carries no signal.
- **Edge weight is floored at 0.65.** The manifest grades a relation only by
  its evidence-pair count, which is 1 for ~97% of them; mapped linearly they
  would fall under the strength slider's 0.55 default and the graph would open
  empty.

Coordinates are not supplied, so `graphModel.ts` runs its deterministic
force-directed layout in a 1000 × 580 viewport.

### 4. `GET /api/v1/entities/:entity_id` — Note detail page

The manifest holds titles and relations but no prose. This endpoint joins an
entity with its note bodies (`output/extractor/`) and the OCR'd source text
(`output/ingest/`) so the detail page can show both. `404` for an unknown id,
which `fetchNote` turns into `null` so `NoteViewer` falls back to its stub.

```jsonc
{
  "entity_id": "entity-066cbbda",
  "title": "Improved Training Procedure for DDPM",
  "tags": ["ddpm", "training"],
  "concepts": [
    { "concept_id": "...", "title": "...", "body": "Nichol and Dhariwal ...",
      "tags": [], "source_doc_id": "...", "source_pages": [7, 8],
      "source_filename": "001-CH6_Sec5.pdf" }
  ],
  "related": [{ "entity_id": "entity-2ce02af4", "title": "Denoising as the Core..." }],
  "source_excerpt": "Sample Diffusion Models Research Proposals ...",
  "page_images": [
    { "doc_id": "9a20...", "source_filename": "001-CH4_Sec1.pdf",
      "page_number": 4, "width": 726, "height": 544 }
  ]
}
```

An entity can cluster several concepts, so `entityDetailToNote` concatenates
their bodies — headed by concept title when there is more than one.

`page_images` lists the scans of every page the entity's notes cite, which is
what the viewer shows as the reference. `source_excerpt` is the same material
as flattened text — retained as a fallback for clients that can't display
images, capped at 1500 characters and drawn from `kind: "text"` blocks only
(tables and figures don't survive flattening).

### 5. `GET /api/v1/pages/:doc_id/:page_number` — the page scan

Returns the rendered page as `image/png`, cached for a day (a `doc_id` is a
content hash, so a page never changes). `404` for an unknown document or page.

The path is rebuilt from `ingest_dir`, the `doc_id` and the stored *basename* —
never from the absolute path in the manifest — so this cannot be walked outside
the output tree, and it keeps working if the worker and API disagree about
where output lives.

`httpBackend` turns each entry into an absolute URL on `ApiPageImage.url`,
ready for an `<img src>`.

### 6. `POST /api/v1/questions` — Graph AI panel

```json
{ "question": "What is the role of the discriminator in a GAN?", "n_results": 5 }
```

`n_results` is fixed at 5 (`QUESTION_N_RESULTS` in `src/api/config.ts`); the
server clamps it to 1..20. The reply is `RagAnswer` from `rag/schema.py`:

```jsonc
{
  "question": "...",
  "answer": "The role of the discriminator ...",   // "" when status is "error"
  "citations": [
    { "concept_id": "9a20...-004-01", "title": "Discriminative Model",
      "source_doc_id": "9a20...", "source_pages": [10, 11],
      "entity_id": "entity-...", "distance": 0.41, "via_graph": false }
  ],
  "status": "ok",
  "error": null
}
```

The panel renders `answer`. Citations are mapped to camelCase and carried on
`ApiAnswer` but not yet displayed — `entityId` lines each one up with a graph
node, if you want to make them clickable.

Two failure modes reach the user as an assistant message: `status: "error"`
(retrieval or generation failed, `error` explains it) and HTTP `409`, which the
server returns while an indexing job is running.

Generation is an LLM call over the corpus and takes seconds — ~7 s for the
example above. The request is abortable; asking a second question abandons the
first.

### 7. Not implemented by this back-end

- **No review/commit step.** `run_indexing_pipeline` writes to Chroma and Neo4j
  *before* the job reports done, so the notes are already committed by the time
  the review cards appear. `commitNotes` re-reads the manifest and returns it;
  rejecting a card changes the summary count and nothing else.
- **No cancel endpoint** for indexing jobs, as noted above.
