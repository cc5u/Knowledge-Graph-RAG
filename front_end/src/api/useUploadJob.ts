/**
 * Drives one upload end-to-end: POST the files, poll the job, hand back the
 * extracted notes, then commit the user's decisions.
 *
 * The component stays declarative — it renders `phase`, `uploadProgress` and
 * `status`, and calls `start` / `cancel` / `commit` / `reset`.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { backend, useMockApi } from './backend';
import { JOB_POLL_INTERVAL_MS } from './config';
import type {
  ApiAtomicNote,
  ApiCommitResponse,
  ApiJobStatus,
  ApiNoteDecision,
  ApiUploadMetadata,
} from './types';

/** Front-end view of where the pipeline is. */
export type UploadPhase =
  | 'idle'
  | 'uploading'    // bytes going up
  | 'parsing'      // server-side OCR / text extraction
  | 'extracting'   // server-side atomic splitting
  | 'ready'        // notes returned, waiting for the user's review
  | 'committing'
  | 'done'
  | 'error';

/** The mock advances in real time, so poll it fast enough to look smooth. */
const POLL_MS = useMockApi ? 250 : JOB_POLL_INTERVAL_MS;

export interface UploadJob {
  phase: UploadPhase;
  /** 0..100 for the upload request itself. */
  uploadProgress: number;
  /** Latest `GET /jobs/:jobId` payload. */
  status: ApiJobStatus | null;
  notes: ApiAtomicNote[];
  error: string | null;
  jobId: string | null;
  start: (files: File[], metadata: ApiUploadMetadata) => Promise<void>;
  commit: (decisions: ApiNoteDecision[]) => Promise<ApiCommitResponse | null>;
  cancel: () => void;
  reset: () => void;
}

export function useUploadJob(): UploadJob {
  const [phase, setPhase] = useState<UploadPhase>('idle');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [status, setStatus] = useState<ApiJobStatus | null>(null);
  const [notes, setNotes] = useState<ApiAtomicNote[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aliveRef = useRef(true);

  const stopPolling = useCallback(() => {
    if (pollRef.current) clearTimeout(pollRef.current);
    pollRef.current = null;
  }, []);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
      stopPolling();
      abortRef.current?.abort();
    };
  }, [stopPolling]);

  const poll = useCallback(
    async (id: string) => {
      if (!aliveRef.current) return;
      try {
        const next = await backend.getJobStatus(id, { signal: abortRef.current?.signal });
        if (!aliveRef.current) return;
        setStatus(next);

        if (next.stage === 'error') {
          setError(next.error ?? 'The back-end failed to process this upload.');
          setPhase('error');
          return;
        }
        if (next.stage === 'done') {
          setNotes(next.notes ?? []);
          setPhase('ready');
          return;
        }

        setPhase(next.stage === 'extracting' ? 'extracting' : 'parsing');
        pollRef.current = setTimeout(() => void poll(id), POLL_MS);
      } catch (err) {
        if (!aliveRef.current) return;
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Lost contact with the back-end.');
        setPhase('error');
      }
    },
    [],
  );

  const start = useCallback(
    async (files: File[], metadata: ApiUploadMetadata) => {
      if (files.length === 0) return;

      stopPolling();
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setPhase('uploading');
      setUploadProgress(0);
      setStatus(null);
      setNotes([]);
      setError(null);
      setJobId(null);

      try {
        const res = await backend.uploadNotes(files, metadata, {
          signal: controller.signal,
          onProgress: (p) => { if (aliveRef.current) setUploadProgress(p); },
        });
        if (!aliveRef.current || controller.signal.aborted) return;

        setJobId(res.jobId);
        setUploadProgress(100);
        setPhase('parsing');
        void poll(res.jobId);
      } catch (err) {
        if (!aliveRef.current || controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Upload failed.');
        setPhase('error');
      }
    },
    [poll, stopPolling],
  );

  const commit = useCallback(
    async (decisions: ApiNoteDecision[]) => {
      if (!jobId) return null;
      setPhase('committing');
      try {
        const res = await backend.commitNotes({ jobId, decisions });
        if (!aliveRef.current) return null;
        setPhase('done');
        return res;
      } catch (err) {
        if (!aliveRef.current) return null;
        setError(err instanceof Error ? err.message : 'Could not save the notes.');
        setPhase('error');
        return null;
      }
    },
    [jobId],
  );

  const cancel = useCallback(() => {
    stopPolling();
    abortRef.current?.abort();
    abortRef.current = null;
    if (jobId) void backend.cancelJob?.(jobId).catch(() => {});
    setPhase('idle');
    setUploadProgress(0);
    setStatus(null);
    setNotes([]);
    setJobId(null);
    setError(null);
  }, [jobId, stopPolling]);

  const reset = useCallback(() => {
    stopPolling();
    abortRef.current?.abort();
    abortRef.current = null;
    setPhase('idle');
    setUploadProgress(0);
    setStatus(null);
    setNotes([]);
    setError(null);
    setJobId(null);
  }, [stopPolling]);

  return { phase, uploadProgress, status, notes, error, jobId, start, commit, cancel, reset };
}
