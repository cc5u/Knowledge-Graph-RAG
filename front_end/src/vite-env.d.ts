/// <reference types="vite/client" />

/** Environment variables read by `src/api/config.ts`. See API_CONTRACT.md. */
interface ImportMetaEnv {
  /** Back-end base URL, e.g. `http://localhost:8000/api`. Empty ⇒ use the mock. */
  readonly VITE_API_BASE_URL?: string;
  /** `"true"` forces the in-browser mock even when a base URL is set. */
  readonly VITE_USE_MOCK_API?: string;
  /** Job polling cadence in ms (default 1000). */
  readonly VITE_JOB_POLL_INTERVAL_MS?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
