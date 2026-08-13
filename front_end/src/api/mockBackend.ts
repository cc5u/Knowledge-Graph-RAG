/**
 * In-browser mock of the back-end.
 *
 * Used whenever `VITE_API_BASE_URL` is unset, so the UI is fully demo-able with
 * no server. It implements the same {@link KnowledgeBackend} interface as
 * `httpBackend`, driving the job pipeline off wall-clock time instead of real
 * OCR/LLM work.
 */

import type { KnowledgeBackend, UploadOptions } from './backend';
import { MOCK_ATOMIC_NOTES, MOCK_GRAPH } from './mockData';
import type {
  ApiAtomicNote,
  ApiGraph,
  ApiGraphEdge,
  ApiGraphNode,
  ApiJobStatus,
  ApiUploadMetadata,
} from './types';

/* Simulated stage durations (ms). */
const PARSE_MS = 4500;
const EXTRACT_MS = 3500;

interface MockJob {
  jobId: string;
  startedAt: number;
  pagesTotal: number;
  metadata: ApiUploadMetadata;
  fileNames: string[];
  notes: ApiAtomicNote[];
  cancelled: boolean;
}

const jobs = new Map<string, MockJob>();

/* ── Graph AI, faked ──────────────────────────────────────────────────────── */

/**
 * Keyword-matched replies for the demo. These are written against the seed
 * graph in `mockData.ts` and are pure fiction — the real Graph AI answers come
 * from `POST /api/v1/questions` over the indexed corpus.
 */
const CANNED: Record<string, string> = {
  connect:
    "The strongest connection in your graph is between **Active Recall ↔ Spaced Repetition** (strength 0.88). Both share a bidirectional 'Mutual Causality' relationship — each method reinforces the other's effectiveness.",
  sleep:
    'Sleep — REM in particular — consolidates memory. Deprivation weakens the encoding pathway feeding **Long-Term Potentiation**, so the whole retention cluster degrades.',
  forget:
    'The **Forgetting Curve** describes exponential decay of retention over time. Spaced repetition flattens it by resetting the curve at each review.',
  recall:
    '**Active Recall** works by forcing retrieval rather than re-reading. The effort of retrieval is what strengthens the trace.',
};

/** Describe the seed graph when no keyword matches. */
function describeGraph(): string {
  if (graph.nodes.length === 0) {
    return 'Your knowledge graph is empty — upload a note and I’ll map the concepts for you.';
  }
  const degree = new Map<string, number>();
  for (const edge of graph.edges) {
    degree.set(edge.source, (degree.get(edge.source) ?? 0) + 1);
    degree.set(edge.target, (degree.get(edge.target) ?? 0) + 1);
  }
  const hub = [...graph.nodes].sort(
    (a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0),
  )[0];
  const categories = graph.categories?.length ?? 0;
  return `Your knowledge graph currently contains **${graph.nodes.length} notes** across ${categories} categor${categories === 1 ? 'y' : 'ies'}, linked by ${graph.edges.length} connections. The most connected node is **${hub.label}** with ${degree.get(hub.id) ?? 0} edges.`;
}

function cannedAnswer(question: string): string {
  const q = question.toLowerCase();
  if (q.includes('connect') || q.includes('strong') || q.includes('link')) return CANNED.connect;
  if (q.includes('sleep') || q.includes('rem') || q.includes('depri')) return CANNED.sleep;
  if (q.includes('forget') || q.includes('curve') || q.includes('decay')) return CANNED.forget;
  if (q.includes('recall') || q.includes('active')) return CANNED.recall;
  return describeGraph();
}

/** Mutable copy of the seed graph — commits append to it. */
let graph: ApiGraph = {
  categories: MOCK_GRAPH.categories,
  nodes: MOCK_GRAPH.nodes.map((n) => ({ ...n })),
  edges: MOCK_GRAPH.edges.map((e) => ({ ...e })),
};

const delay = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** Rough page estimate so the "x / y pages" counter has something to show. */
function estimatePages(files: File[]): number {
  const bytes = files.reduce((sum, f) => sum + f.size, 0);
  const isPdf = files.some((f) => f.name.toLowerCase().endsWith('.pdf'));
  if (!isPdf) return files.length;
  return Math.max(files.length, Math.min(500, Math.round(bytes / 380_000) || 24));
}

/** Free spot for a new node, spiralling out from the centre of the viewport. */
function placeNode(index: number): { x: number; y: number } {
  const angle = index * 2.399963; // golden angle
  const radius = 60 + index * 26;
  return {
    x: Math.max(60, Math.min(940, 500 + Math.cos(angle) * radius)),
    y: Math.max(60, Math.min(520, 290 + Math.sin(angle) * radius * 0.58)),
  };
}

export const mockBackend: KnowledgeBackend = {
  async uploadNotes(files: File[], metadata: ApiUploadMetadata, opts: UploadOptions = {}) {
    const jobId = `mock-${Date.now().toString(36)}`;

    // Simulate the bytes going up the wire.
    const steps = 30;
    for (let i = 1; i <= steps; i++) {
      if (opts.signal?.aborted) throw new Error('Upload cancelled');
      await delay(70);
      opts.onProgress?.((i / steps) * 100);
    }

    jobs.set(jobId, {
      jobId,
      startedAt: Date.now(),
      pagesTotal: estimatePages(files),
      metadata,
      fileNames: files.map((f) => f.name),
      notes: MOCK_ATOMIC_NOTES.map((n) => ({
        ...n,
        id: `${jobId}-${n.id}`,
        sourceFile: files[0]?.name,
        links: n.links?.map((l) => ({ ...l, source: `${jobId}-${n.id}` })),
      })),
      cancelled: false,
    });

    return { jobId, acceptedFiles: files.map((f) => ({ name: f.name, size: f.size })) };
  },

  async getJobStatus(jobId): Promise<ApiJobStatus> {
    const job = jobs.get(jobId);
    if (!job) return { jobId, stage: 'error', progress: 0, error: 'Unknown job id' };
    if (job.cancelled) return { jobId, stage: 'error', progress: 0, error: 'Job cancelled' };

    const elapsed = Date.now() - job.startedAt;

    if (elapsed < PARSE_MS) {
      const t = elapsed / PARSE_MS;
      return {
        jobId,
        stage: 'parsing',
        progress: t * 100,
        message: t < 0.25 ? 'Chunking document into segments' : 'Parsing text',
        pagesParsed: Math.round(t * job.pagesTotal),
        pagesTotal: job.pagesTotal,
      };
    }

    if (elapsed < PARSE_MS + EXTRACT_MS) {
      const t = (elapsed - PARSE_MS) / EXTRACT_MS;
      return {
        jobId,
        stage: 'extracting',
        progress: t * 100,
        message:
          t < 0.3 ? 'Reading source text…'
          : t < 0.6 ? 'Isolating distinct concepts…'
          : t < 0.85 ? 'Generating atomic titles and summaries…'
          : 'Assigning tags and relationships…',
        pagesParsed: job.pagesTotal,
        pagesTotal: job.pagesTotal,
      };
    }

    return {
      jobId,
      stage: 'done',
      progress: 100,
      pagesParsed: job.pagesTotal,
      pagesTotal: job.pagesTotal,
      notes: job.notes,
    };
  },

  async cancelJob(jobId) {
    const job = jobs.get(jobId);
    if (job) job.cancelled = true;
  },

  async commitNotes({ jobId, decisions }) {
    const job = jobs.get(jobId);
    await delay(400);

    const approved = new Map(
      decisions.filter((d) => d.approved).map((d) => [d.id, d]),
    );
    const notes = (job?.notes ?? []).filter((n) => approved.has(n.id));

    const newNodes: ApiGraphNode[] = notes.map((note, i) => ({
      id: note.id,
      label: approved.get(note.id)?.title ?? note.title,
      category: note.category ?? job?.metadata.categories?.[0] ?? 'neuroscience',
      weight: 0.6,
      isNew: true,
      ...placeNode(graph.nodes.length + i - MOCK_GRAPH.nodes.length + 1),
    }));

    const knownIds = new Set([...graph.nodes, ...newNodes].map((n) => n.id));

    const newEdges: ApiGraphEdge[] = [];
    for (const note of notes) {
      for (const link of note.links ?? []) {
        if (knownIds.has(link.source) && knownIds.has(link.target)) newEdges.push(link);
      }
      // Links the user drew by hand in the Configure step apply to every note.
      for (const conn of job?.metadata.connections ?? []) {
        if (!knownIds.has(conn.noteId)) continue;
        newEdges.push({
          source: conn.direction === 'from' ? conn.noteId : note.id,
          target: conn.direction === 'from' ? note.id : conn.noteId,
          type: conn.type,
          weight: 0.8,
          label: conn.label,
        });
      }
    }

    graph = {
      categories: graph.categories,
      nodes: [...graph.nodes.map((n) => ({ ...n, isNew: false })), ...newNodes],
      edges: [...graph.edges, ...newEdges],
    };

    return { noteIds: newNodes.map((n) => n.id), graph };
  },

  async fetchGraph() {
    await delay(120);
    return graph;
  },

  async fetchNote() {
    // The mock has no note bodies — NoteViewer falls back to its own sample
    // content for the seed notes.
    return null;
  },

  async askQuestion(question) {
    await delay(900);
    return {
      question,
      answer: cannedAnswer(question),
      citations: [],
      status: 'ok' as const,
    };
  },
};
