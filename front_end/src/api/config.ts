/**
 * API configuration.
 *
 * Point the front-end at the Knowledge-Graph RAG back-end by creating a
 * `.env.local` file:
 *
 *     VITE_API_BASE_URL=http://localhost:8000/api
 *
 * When `VITE_API_BASE_URL` is empty the app falls back to the in-browser mock
 * back-end (`src/api/mockBackend.ts`) so the UI stays fully demo-able.
 */

const rawBase = (import.meta.env.VITE_API_BASE_URL ?? '').trim();

/** Base URL with any trailing slash removed. Empty string ⇒ no back-end. */
export const API_BASE_URL = rawBase.replace(/\/+$/, '');

/** True when a real back-end is configured. */
export const isBackendConfigured = API_BASE_URL !== '';

/** Force the mock even if a base URL is set: `VITE_USE_MOCK_API=true`. */
export const useMockApi =
  !isBackendConfigured || String(import.meta.env.VITE_USE_MOCK_API ?? '') === 'true';

/** How often the Upload page polls the job endpoint, in ms. */
export const JOB_POLL_INTERVAL_MS = Number(
  import.meta.env.VITE_JOB_POLL_INTERVAL_MS ?? 1000,
);

/** Endpoint paths, relative to `API_BASE_URL` (which already ends in `/api`). */
export const ENDPOINTS = {
  /** `POST` multipart `files[]` → `{ job_id, ... }`. */
  indexingJobs: '/v1/indexing-jobs',
  /** `GET` → the job snapshot, polled once a second while indexing runs. */
  indexingJob: (jobId: string) => `/v1/indexing-jobs/${encodeURIComponent(jobId)}`,
  /** `GET` → `resolved_entities.json` verbatim; the source of the graph. */
  resolvedEntities: '/v1/resolved-entities',
  /** `GET` → one entity joined with its note bodies and source text. */
  entity: (entityId: string) => `/v1/entities/${encodeURIComponent(entityId)}`,
  /** `GET` → the rendered scan of one source page, as a PNG. */
  pageImage: (docId: string, pageNumber: number) =>
    `/v1/pages/${encodeURIComponent(docId)}/${pageNumber}`,
  /** `POST` → a GraphRAG answer for the Graph AI panel. */
  questions: '/v1/questions',
} as const;

/**
 * How many notes the retriever pulls per question. Fixed at 5 — the server
 * clamps this to 1..20, and 5 is what the Graph AI panel is tuned for.
 */
export const QUESTION_N_RESULTS = 5;

/**
 * Client-side upload guard rails. These mirror the server's own limits in
 * `backend/main.py` (`_SUPPORTED_EXTENSIONS`) and `backend/config.py`
 * (`RAG_MAX_FILES`, `RAG_MAX_UPLOAD_BYTES`) — keeping them in step means the
 * user is told locally instead of collecting a 413/415 for the whole batch.
 */
export const UPLOAD_LIMITS = {
  /** The server rejects the entire job above this count, so cap the picker. */
  maxFiles: 10,
  maxFileBytes: 50 * 1024 * 1024,
  acceptedExtensions: ['pdf', 'png', 'jpg', 'jpeg', 'heic'],
  /** `accept` attribute for the hidden `<input type="file">`. */
  accept: '.pdf,.png,.jpg,.jpeg,.heic,application/pdf,image/*',
};
