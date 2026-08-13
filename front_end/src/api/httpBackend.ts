/**
 * HTTP implementation of {@link KnowledgeBackend}, against the Knowledge-Graph
 * RAG API in `backend/main.py`.
 *
 * Wire flow, as required by that service:
 *
 *   1. `POST /api/v1/indexing-jobs`      multipart `files[]`  → `{ job_id }`
 *   2. `GET  /api/v1/indexing-jobs/:id`  polled once a second → job snapshot
 *   3. `GET  /api/v1/resolved-entities`  → `resolved_entities.json` → the graph
 *
 * `fetch` everywhere except the upload, which uses `XMLHttpRequest` so the
 * progress bar gets real byte-level events. The translation between the
 * server's vocabulary and the UI's lives in `ragManifest.ts`.
 */

import { API_BASE_URL, ENDPOINTS, QUESTION_N_RESULTS, UPLOAD_LIMITS } from './config';
import type {
  ApiCommitRequest,
  ApiCommitResponse,
  ApiGraph,
  ApiJobStatus,
  ApiNoteDetail,
  ApiUploadResponse,
} from './types';
import { ApiError } from './types';
import type { KnowledgeBackend, UploadOptions } from './backend';
import {
  entityCategoryIndex,
  entityDetailToNote,
  jobDocIds,
  jobMessage,
  jobPageCount,
  jobProgress,
  jobStage,
  manifestToGraph,
  manifestToNotes,
  ragAnswerToApi,
  type RagAnswerWire,
  type RagEntityDetail,
  type RagJobCreated,
  type RagJobSnapshot,
  type RagManifest,
} from './ragManifest';

function url(path: string): string {
  return `${API_BASE_URL}${path}`;
}

/** FastAPI puts the useful part of an error in `detail`, which may be an object. */
function describeError(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    if (typeof parsed.detail === 'string') return parsed.detail;
    if (parsed.detail) return JSON.stringify(parsed.detail);
  } catch {
    /* not JSON — fall through to the raw body */
  }
  return body || `Request failed (${status})`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url(path), {
      headers: { Accept: 'application/json', ...(init?.headers ?? {}) },
      ...init,
    });
  } catch (err) {
    throw new ApiError(
      `Cannot reach the back-end at ${API_BASE_URL}. Is it running?`,
      undefined,
      err,
    );
  }

  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new ApiError(describeError(res.status, body), res.status, body);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/**
 * The manifest is ~200 KB and every graph load already fetches it, so the last
 * copy is kept to spell a note's category the same way its node is coloured
 * without paying for a second download on every click. Refreshed by any call
 * that fetches it, which is how a newly indexed job invalidates it.
 */
let cachedManifest: RagManifest | null = null;

async function fetchManifest(signal?: AbortSignal): Promise<RagManifest> {
  const manifest = await request<RagManifest>(ENDPOINTS.resolvedEntities, { signal });
  cachedManifest = manifest;
  return manifest;
}

function fetchSnapshot(jobId: string, signal?: AbortSignal): Promise<RagJobSnapshot> {
  return request<RagJobSnapshot>(ENDPOINTS.indexingJob(jobId), { signal });
}

/**
 * The manifest only exists once something has been indexed. An empty graph is
 * the honest answer for a fresh install, not an error the page should show.
 */
async function fetchGraphOrEmpty(
  newDocIds: string[] = [],
  signal?: AbortSignal,
): Promise<ApiGraph> {
  try {
    return manifestToGraph(await fetchManifest(signal), newDocIds);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return { nodes: [], edges: [], categories: [] };
    }
    throw err;
  }
}

export const httpBackend: KnowledgeBackend = {
  uploadNotes(files, _metadata, opts: UploadOptions = {}) {
    if (files.length > UPLOAD_LIMITS.maxFiles) {
      return Promise.reject(
        new ApiError(`At most ${UPLOAD_LIMITS.maxFiles} files can be indexed at once.`),
      );
    }

    // NOTE: this back-end indexes the file bytes and nothing else — it has no
    // field for the title, categories or manual connections collected in the
    // Configure step, so `metadata` is deliberately not sent.
    const form = new FormData();
    for (const file of files) form.append('files', file, file.name);

    return new Promise<ApiUploadResponse>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', url(ENDPOINTS.indexingJobs));
      xhr.responseType = 'json';
      xhr.setRequestHeader('Accept', 'application/json');

      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) opts.onProgress?.((e.loaded / e.total) * 100);
      };

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          opts.onProgress?.(100);
          const body = (xhr.response ?? {}) as RagJobCreated;
          if (!body.job_id) {
            reject(new ApiError('Upload response is missing "job_id"', xhr.status, body));
            return;
          }
          resolve({
            jobId: body.job_id,
            acceptedFiles: (body.files ?? []).map((f) => ({
              name: f.filename,
              size: f.size_bytes,
            })),
          });
        } else {
          const detail =
            typeof xhr.response === 'object' && xhr.response
              ? describeError(xhr.status, JSON.stringify(xhr.response))
              : `Upload failed (${xhr.status})`;
          reject(new ApiError(detail, xhr.status, xhr.response));
        }
      };
      xhr.onerror = () =>
        reject(new ApiError(`Cannot reach the back-end at ${API_BASE_URL}. Is it running?`));
      xhr.onabort = () => reject(new ApiError('Upload cancelled'));

      opts.signal?.addEventListener('abort', () => xhr.abort(), { once: true });
      xhr.send(form);
    });
  },

  async getJobStatus(jobId, opts = {}) {
    const snapshot = await fetchSnapshot(jobId, opts.signal);
    const stage = jobStage(snapshot);

    const status: ApiJobStatus = {
      jobId: snapshot.job_id,
      stage,
      progress: jobProgress(snapshot),
      message: jobMessage(snapshot),
    };

    if (stage === 'error') {
      status.error =
        snapshot.error ??
        snapshot.result?.issues?.[0] ??
        'The indexing pipeline failed.';
      return status;
    }

    if (stage === 'done') {
      // The pipeline writes the manifest as its final act, so by the time the
      // job reports done the graph is already on disk — fetch it once here and
      // the review screen and the graph page both have their data.
      const docIds = jobDocIds(snapshot);
      const pages = jobPageCount(snapshot);
      if (pages > 0) {
        status.pagesTotal = pages;
        status.pagesParsed = pages;
      }
      try {
        const manifest = await fetchManifest(opts.signal);
        status.notes = manifestToNotes(manifest, docIds);
        status.graph = manifestToGraph(manifest, docIds);
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) throw err;
        status.notes = [];
      }
    }

    return status;
  },

  /**
   * This back-end has no review step: `run_indexing_pipeline` writes to Chroma
   * and Neo4j before the job reports done, so by the time the user sees the
   * cards the notes are already committed. Rejecting one here removes it from
   * the summary count but cannot un-index it — there is no server-side call
   * that would. All this does is hand back the freshly written graph.
   */
  async commitNotes(req: ApiCommitRequest, opts = {}) {
    const approved = req.decisions.filter((d) => d.approved).map((d) => d.id);
    let docIds: string[] = [];
    try {
      docIds = jobDocIds(await fetchSnapshot(req.jobId, opts.signal));
    } catch {
      /* the job's TTL may have lapsed; the graph is still worth returning */
    }
    const graph = await fetchGraphOrEmpty(docIds, opts.signal);
    const approvedSet = new Set(approved);
    return {
      noteIds: graph.nodes.filter((n) => n.isNew && approvedSet.has(n.id)).map((n) => n.id),
      graph,
    } satisfies ApiCommitResponse;
  },

  fetchGraph(opts = {}) {
    return fetchGraphOrEmpty([], opts.signal);
  },

  /**
   * `null` on 404 makes `NoteViewer` fall back to the stub it builds from the
   * graph node, which still has the title, category and neighbours.
   */
  async fetchNote(id, opts = {}): Promise<ApiNoteDetail | null> {
    try {
      const detail = await request<RagEntityDetail>(ENDPOINTS.entity(id), {
        signal: opts.signal,
      });
      const manifest = cachedManifest ?? (await fetchManifest(opts.signal));
      const category = entityCategoryIndex(manifest).get(id) ?? 'other';
      // Page scans are loaded by the browser, not by us, so they need absolute
      // URLs rather than the API-relative paths every other call uses.
      return entityDetailToNote(detail, category, (docId, page) =>
        url(ENDPOINTS.pageImage(docId, page)),
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) return null;
      throw err;
    }
  },

  /**
   * Answers are generated by an LLM over the indexed corpus, so this can take
   * tens of seconds. The caller owns the timeout via `opts.signal`.
   *
   * The server answers 409 while an indexing job is in flight; that arrives as
   * an `ApiError` carrying its explanation, which the panel shows as-is.
   */
  async askQuestion(question, opts = {}) {
    const wire = await request<RagAnswerWire>(ENDPOINTS.questions, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, n_results: QUESTION_N_RESULTS }),
      signal: opts.signal,
    });
    return ragAnswerToApi(wire);
  },
};
