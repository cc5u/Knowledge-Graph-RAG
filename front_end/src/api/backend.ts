/**
 * The single interface every page talks to.
 *
 * `backend` resolves to the HTTP client when `VITE_API_BASE_URL` is set, and to
 * the in-browser mock otherwise — so the UI behaves identically with or without
 * a running server.
 */

import { useMockApi } from './config';
import { httpBackend } from './httpBackend';
import { mockBackend } from './mockBackend';
import type {
  ApiAnswer,
  ApiCommitRequest,
  ApiCommitResponse,
  ApiGraph,
  ApiJobStatus,
  ApiNoteDetail,
  ApiUploadMetadata,
  ApiUploadResponse,
} from './types';

export interface UploadOptions {
  /** Called with 0..100 as the request body is written to the socket. */
  onProgress?: (percent: number) => void;
  signal?: AbortSignal;
}

export interface RequestOptions {
  signal?: AbortSignal;
}

export interface KnowledgeBackend {
  /** `POST /notes/upload` — multipart: `files[]` + `metadata` (JSON string). */
  uploadNotes(
    files: File[],
    metadata: ApiUploadMetadata,
    opts?: UploadOptions,
  ): Promise<ApiUploadResponse>;

  /** `GET /jobs/:jobId` — polled until `stage` is `done` or `error`. */
  getJobStatus(jobId: string, opts?: RequestOptions): Promise<ApiJobStatus>;

  /** `POST /jobs/:jobId/cancel` — optional; failures are ignored by the UI. */
  cancelJob?(jobId: string): Promise<void>;

  /** `POST /notes/commit` — persists the user's approve/reject decisions. */
  commitNotes(req: ApiCommitRequest, opts?: RequestOptions): Promise<ApiCommitResponse>;

  /** `GET /graph` — everything the Knowledge Graph page renders. */
  fetchGraph(opts?: RequestOptions): Promise<ApiGraph>;

  /** `GET /notes/:id` — `null` when the back-end has no detail for that id. */
  fetchNote(id: string, opts?: RequestOptions): Promise<ApiNoteDetail | null>;

  /** `POST /questions` — the Graph AI panel's answer to a free-text question. */
  askQuestion(question: string, opts?: RequestOptions): Promise<ApiAnswer>;
}

export const backend: KnowledgeBackend = useMockApi ? mockBackend : httpBackend;

export { useMockApi };
