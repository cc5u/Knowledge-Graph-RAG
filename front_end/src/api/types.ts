/**
 * ─────────────────────────────────────────────────────────────────────────────
 *  Front-end ⇄ Back-end contract
 * ─────────────────────────────────────────────────────────────────────────────
 *  Every shape the back-end is expected to send or receive lives in this file.
 *  Nothing here depends on React — it is the single source of truth for both
 *  sides of the wire.
 *
 *  Flow:
 *    1. "Upload Note" page  →  POST  /notes/upload        (multipart)   → jobId
 *    2. "Upload Note" page  →  GET   /jobs/:jobId         (poll)        → ApiJobStatus
 *    3. user reviews the extracted atomic notes
 *    4. "Upload Note" page  →  POST  /notes/commit                      → ApiCommitResponse
 *    5. "Knowledge Graph"   →  GET   /graph                             → ApiGraph
 *    6. "Note" page         →  GET   /notes/:id                         → ApiNoteDetail
 */

/* ── Categories ──────────────────────────────────────────────────────────── */

/** A tag category — drives node colour, legend and the sidebar folders. */
export interface ApiCategory {
  /** Stable machine id, e.g. `"neuroscience"`. */
  id: string;
  /** Human label, e.g. `"Neuroscience"`. */
  label: string;
  /** Optional hex colour. If omitted the front-end assigns one from a palette. */
  color?: string;
}

/* ── Graph ───────────────────────────────────────────────────────────────── */

export type EdgeType = 'bidirectional' | 'unidirectional';

export interface ApiGraphNode {
  /** Stable note id — also used by `GET /notes/:id`. */
  id: string;
  /** Node label drawn under the circle. */
  label: string;
  /** `ApiCategory.id` this note belongs to. */
  category: string;
  /** 0..1 relative importance → node radius. Defaults to 0.5. */
  weight?: number;
  /**
   * Optional layout coordinates in the graph viewport (x: 0..1000, y: 0..580).
   * Omit them and the front-end computes a deterministic force-directed layout.
   */
  x?: number;
  y?: number;
  /** Marks the node as freshly created so the UI can highlight it. */
  isNew?: boolean;
}

export interface ApiGraphEdge {
  /** Source node id. */
  source: string;
  /** Target node id. For `unidirectional` the arrow points source → target. */
  target: string;
  type: EdgeType;
  /** 0..1 connection strength — filtered by the "min. strength" slider. */
  weight: number;
  /** Relationship label drawn on the edge, e.g. `"Causal Mechanism"`. */
  label: string;
}

export interface ApiGraph {
  nodes: ApiGraphNode[];
  edges: ApiGraphEdge[];
  /** Optional — categories referenced by `node.category`. */
  categories?: ApiCategory[];
}

/* ── Note detail ─────────────────────────────────────────────────────────── */

/** A rendered scan of one source page, shown as the note's reference. */
export interface ApiPageImage {
  /** Fully-qualified URL — drop it straight into an `<img src>`. */
  url: string;
  pageNumber: number;
  /** File the page came from, e.g. `001-CH4_Sec1.pdf`. */
  sourceFile: string;
  /** Intrinsic size, so the layout can reserve space before the image loads. */
  width: number;
  height: number;
}

export interface ApiNoteDetail {
  id: string;
  title: string;
  category: string;
  summary: string;
  /** Markdown-ish body (`##` headings, `**bold**`, `-` lists, pipe tables). */
  content: string;
  sourceFile?: string;
  sourcePages?: string;
  sourceExcerpt?: string;
  /**
   * The source pages themselves. Preferred over `sourceExcerpt` — the viewer
   * shows the scans when these are present and falls back to the text when a
   * back-end cannot render pages.
   */
  pageImages?: ApiPageImage[];
  /** Ids of related notes shown as chips at the bottom of the note. */
  relatedIds?: string[];
}

/* ── Upload ──────────────────────────────────────────────────────────────── */

/** A connection the user drew by hand in the "Configure Note" step. */
export interface ApiProposedConnection {
  /** Existing note id the upload should be linked to. */
  noteId: string;
  type: EdgeType;
  /** For `unidirectional`: `to` = new → existing, `from` = existing → new. */
  direction: 'to' | 'from';
  label: string;
}

/** Sent alongside the files as the `metadata` multipart field (JSON string). */
export interface ApiUploadMetadata {
  /** Title the user typed for the source document. */
  title?: string;
  /** `ApiCategory.id`s selected by the user. */
  categories?: string[];
  /** Manual links to existing notes. */
  connections?: ApiProposedConnection[];
}

export interface ApiUploadResponse {
  /** Id used to poll `GET /jobs/:jobId`. */
  jobId: string;
  /** Optional echo of what the server accepted. */
  acceptedFiles?: { name: string; size: number }[];
}

/* ── Job status ──────────────────────────────────────────────────────────── */

/**
 * Server-side pipeline stages, in order.
 *  - `queued`     — accepted, not started
 *  - `parsing`    — OCR / text extraction (report `pagesParsed` / `pagesTotal`)
 *  - `extracting` — LLM atomic splitting + knowledge extraction
 *  - `done`       — `notes` is populated and ready for review
 *  - `error`      — `error` holds a user-facing message
 */
export type JobStage = 'queued' | 'parsing' | 'extracting' | 'done' | 'error';

export interface ApiJobStatus {
  jobId: string;
  stage: JobStage;
  /** 0..100 progress *within the current stage*. */
  progress: number;
  /** Optional one-line status shown under the spinner. */
  message?: string;
  pagesParsed?: number;
  pagesTotal?: number;
  /** Set when `stage === 'error'`. */
  error?: string;
  /** Required when `stage === 'done'` — the notes the user will review. */
  notes?: ApiAtomicNote[];
  /**
   * Optional. When present, the Knowledge Graph page shows this graph right
   * after the commit instead of re-fetching `GET /graph`.
   */
  graph?: ApiGraph;
}

/** One atomic note produced by the back-end's knowledge extraction. */
export interface ApiAtomicNote {
  id: string;
  title: string;
  /** 1–3 sentence abstract shown on the review card. */
  summary: string;
  /** Full body, shown when the card is expanded. */
  content: string;
  /** Free-form display tags, e.g. `["Neuroscience", "Memory"]`. */
  tags: string[];
  /** `ApiCategory.id` used for colouring. Falls back to the first tag. */
  category?: string;
  sourceFile?: string;
  sourcePages?: string;
  /** Connections the back-end proposes for this note. */
  links?: ApiGraphEdge[];
}

/* ── Commit ──────────────────────────────────────────────────────────────── */

/** The user's accept/reject verdict for one extracted note. */
export interface ApiNoteDecision {
  id: string;
  approved: boolean;
  /** Present when the user renamed the note in the review step. */
  title?: string;
}

export interface ApiCommitRequest {
  jobId: string;
  decisions: ApiNoteDecision[];
}

export interface ApiCommitResponse {
  /** Ids that were persisted. */
  noteIds?: string[];
  /**
   * The full graph after the commit. Strongly preferred — it lets the
   * Knowledge Graph page update without a second round-trip.
   */
  graph?: ApiGraph;
}

/* ── Graph AI ────────────────────────────────────────────────────────────── */

/** One retrieved note the answer was grounded in. */
export interface ApiCitation {
  conceptId: string;
  title: string;
  sourceDocId: string;
  sourcePages: number[];
  /** Resolved entity the concept belongs to — the graph node id, when known. */
  entityId?: string;
  /** True when the note was pulled in by graph expansion, not vector search. */
  viaGraph: boolean;
}

/** The Graph AI panel's answer to one question. */
export interface ApiAnswer {
  question: string;
  /** Empty when `status` is `error`. */
  answer: string;
  citations: ApiCitation[];
  status: 'ok' | 'error';
  /** User-facing reason the question could not be answered. */
  error?: string;
}

/* ── Errors ──────────────────────────────────────────────────────────────── */

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    readonly detail?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
