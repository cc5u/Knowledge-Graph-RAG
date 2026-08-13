/**
 * The Knowledge-Graph RAG back-end's own wire shapes, and the projection from
 * those onto the front-end contract in `types.ts`.
 *
 * The back-end speaks in indexing jobs and an *entity-resolution manifest*
 * (`output/entity_resolution/resolved_entities.json`); the UI speaks in job
 * stages and an `ApiGraph`. Everything that reconciles the two lives here, so
 * `httpBackend.ts` stays a thin HTTP layer and the components stay unaware
 * that either vocabulary exists.
 *
 * Sources of truth on the server side:
 *   backend/models.py                — JobCreated, JobStatusResponse, ProgressEvent
 *   backend/pipeline.py              — the stage names emitted during a run
 *   entity_resolution/schema.py      — EntityResolutionManifest
 */

import type {
  ApiAnswer,
  ApiAtomicNote,
  ApiCategory,
  ApiGraph,
  ApiGraphEdge,
  ApiGraphNode,
  ApiNoteDetail,
  JobStage,
} from './types';

/* ── Back-end wire shapes ─────────────────────────────────────────────────── */

export interface RagUploadReceipt {
  filename: string;
  size_bytes: number;
}

export interface RagJobCreated {
  job_id: string;
  status: 'queued';
  files: RagUploadReceipt[];
  status_url: string;
  events_url: string;
}

/** `DomainJobStatus` in `backend/models.py`. */
export type RagJobState =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'partial'
  | 'failed'
  | 'canceled';

export interface RagProgressEvent {
  id: number;
  timestamp: string;
  status: RagJobState;
  stage: string;
  message: string;
  details: Record<string, unknown>;
}

export interface RagFileResult {
  filename: string;
  doc_id: string;
  ingest_status: string;
  ingest_error: string | null;
  page_count: number | null;
  extraction_status: string | null;
  extraction_error: string | null;
}

export interface RagJobResult {
  status: 'succeeded' | 'partial' | 'failed';
  files: RagFileResult[];
  issues: string[];
  stages: Record<string, unknown>;
}

export interface RagJobSnapshot {
  job_id: string;
  status: RagJobState;
  rq_status: string;
  stage: string;
  message: string;
  files: RagUploadReceipt[];
  events: RagProgressEvent[];
  result: RagJobResult | null;
  error: string | null;
  enqueued_at: string | null;
  started_at: string | null;
  ended_at: string | null;
}

/** One cluster of extracted notes judged to describe the same thing. */
export interface RagEntity {
  entity_id: string;
  title: string;
  tags: string[];
  member_concept_ids: string[];
  source_doc_ids: string[];
}

export interface RagRelation {
  source_entity_id: string;
  target_entity_id: string;
  relation_type: string;
  evidence_concept_ids: [string, string][];
}

/** One extracted note, as stored in `output/extractor/<doc_id>.json`. */
export interface RagConceptDetail {
  concept_id: string;
  title: string;
  body: string;
  tags: string[];
  source_doc_id: string;
  source_pages: number[];
  source_filename: string;
}

/** One rendered page scan, fetchable from `/api/v1/pages/:doc_id/:page`. */
export interface RagPageImage {
  doc_id: string;
  source_filename: string;
  page_number: number;
  width: number;
  height: number;
}

/** `GET /api/v1/entities/:id` — the entity joined with its bodies and sources. */
export interface RagEntityDetail {
  entity_id: string;
  title: string;
  tags: string[];
  concepts: RagConceptDetail[];
  related: { entity_id: string; title: string }[];
  source_excerpt: string;
  page_images: RagPageImage[];
}

/** `resolved_entities.json`, as written by `entity_resolution/pipeline.py`. */
export interface RagManifest {
  generated_at: string;
  model: string;
  note_count: number;
  candidate_pair_count: number;
  judged_pair_count: number;
  cached_judgment_count: number;
  entities: RagEntity[];
  relations: RagRelation[];
  skipped_files: string[];
  status: 'ok' | 'error';
  error: string | null;
}

/* ── Job progress ─────────────────────────────────────────────────────────── */

/**
 * Overall completion for each stage `backend/pipeline.py` emits, as
 * `[startPercent, endPercent]`. The pipeline reports which stage it is in but
 * not how far through it is, so a stage entering gives its lower bound and the
 * bar advances in steps — except during ingestion, which reports
 * `{ current, total }` per file and can be interpolated properly.
 */
const STAGE_RANGES: Record<string, [number, number]> = {
  queued: [0, 4],
  starting: [4, 8],
  ingesting: [8, 55],
  extracting: [55, 70],
  resolving_entities: [70, 82],
  indexing_vectorstore: [82, 92],
  indexing_graph: [92, 99],
  completed: [100, 100],
  failed: [100, 100],
};

/** Stages that mean "the document itself is still being read". */
const PARSING_STAGES = new Set(['queued', 'starting', 'ingesting']);

function lastEvent(snapshot: RagJobSnapshot): RagProgressEvent | undefined {
  return snapshot.events.length ? snapshot.events[snapshot.events.length - 1] : undefined;
}

/** 0..100 across the whole pipeline. */
export function jobProgress(snapshot: RagJobSnapshot): number {
  if (snapshot.status === 'succeeded' || snapshot.status === 'partial') return 100;

  const event = lastEvent(snapshot);
  const stage = event?.stage ?? snapshot.stage;
  const [start, end] = STAGE_RANGES[stage] ?? [0, 0];

  // Ingestion is the long pole and is the one stage with a per-file counter.
  if (stage === 'ingesting' && event) {
    const current = Number(event.details.current);
    const total = Number(event.details.total);
    if (Number.isFinite(current) && Number.isFinite(total) && total > 0) {
      return Math.round(start + ((end - start) * (current - 1)) / total);
    }
  }
  return start;
}

/** Collapse the back-end's six-stage pipeline onto the UI's four phases. */
export function jobStage(snapshot: RagJobSnapshot): JobStage {
  if (snapshot.status === 'failed' || snapshot.status === 'canceled') return 'error';
  if (snapshot.status === 'succeeded' || snapshot.status === 'partial') return 'done';
  const stage = lastEvent(snapshot)?.stage ?? snapshot.stage;
  return PARSING_STAGES.has(stage) ? 'parsing' : 'extracting';
}

/** `doc_id`s this job produced — used to mark its entities as new. */
export function jobDocIds(snapshot: RagJobSnapshot): string[] {
  return (snapshot.result?.files ?? [])
    .filter((file) => file.ingest_status === 'ok')
    .map((file) => file.doc_id);
}

/** Total pages read across the job's files, or 0 while it is still running. */
export function jobPageCount(snapshot: RagJobSnapshot): number {
  return (snapshot.result?.files ?? []).reduce(
    (sum, file) => sum + (file.page_count ?? 0),
    0,
  );
}

/**
 * A `partial` job still indexed something, so it is not an error — but the
 * warnings matter. Surfaced as the job's message rather than swallowed.
 */
export function jobMessage(snapshot: RagJobSnapshot): string {
  const issues = snapshot.result?.issues ?? [];
  if (snapshot.status === 'partial' && issues.length) {
    return `${snapshot.message} ${issues.length} warning(s): ${issues[0]}`;
  }
  return snapshot.message;
}

/* ── Manifest → graph ─────────────────────────────────────────────────────── */

/** Distinct colours for the categories the legend shows individually. */
const PALETTE = [
  '#14b8a6', '#6366f1', '#f59e0b', '#f43f5e',
  '#0ea5e9', '#a855f7', '#84cc16', '#ec4899',
];

/**
 * Entity tags are free-form, and a corpus of ~60 entities routinely carries
 * ~140 distinct ones — far too many to colour or to fit in a legend. The most
 * frequent tags become categories; the long tail collapses into "Other".
 */
const MAX_CATEGORIES = PALETTE.length;
const OTHER_CATEGORY: Required<ApiCategory> = {
  id: 'other',
  label: 'Other',
  color: '#64748b',
};

function slug(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

function titleCase(value: string): string {
  return value.replace(/\b\w/g, (c) => c.toUpperCase());
}

function normalizedTags(entity: RagEntity): string[] {
  return entity.tags.map((tag) => tag.trim().toLowerCase()).filter(Boolean);
}

/**
 * Pick each entity's most globally-common tag. Ties break on the shorter tag
 * and then alphabetically, so the same manifest always yields the same graph.
 */
function dominantTag(entity: RagEntity, frequency: Map<string, number>): string | null {
  const tags = normalizedTags(entity);
  if (!tags.length) return null;
  return tags.reduce((best, tag) => {
    const a = frequency.get(tag) ?? 0;
    const b = frequency.get(best) ?? 0;
    if (a !== b) return a > b ? tag : best;
    if (tag.length !== best.length) return tag.length < best.length ? tag : best;
    return tag < best ? tag : best;
  });
}

function buildCategories(entities: RagEntity[]): {
  categories: Required<ApiCategory>[];
  categoryOf: Map<string, string>;
} {
  const frequency = new Map<string, number>();
  for (const entity of entities) {
    for (const tag of normalizedTags(entity)) {
      frequency.set(tag, (frequency.get(tag) ?? 0) + 1);
    }
  }

  const dominant = new Map<string, string | null>();
  const entityCount = new Map<string, number>();
  for (const entity of entities) {
    const tag = dominantTag(entity, frequency);
    dominant.set(entity.entity_id, tag);
    if (tag) entityCount.set(tag, (entityCount.get(tag) ?? 0) + 1);
  }

  const ranked = [...entityCount.entries()]
    .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0]))
    .slice(0, MAX_CATEGORIES)
    .map(([tag]) => tag);
  const promoted = new Set(ranked);

  const categories: Required<ApiCategory>[] = ranked.map((tag, i) => ({
    id: slug(tag),
    label: titleCase(tag),
    color: PALETTE[i % PALETTE.length],
  }));

  const categoryOf = new Map<string, string>();
  let usedOther = false;
  for (const entity of entities) {
    const tag = dominant.get(entity.entity_id) ?? null;
    if (tag && promoted.has(tag)) {
      categoryOf.set(entity.entity_id, slug(tag));
    } else {
      categoryOf.set(entity.entity_id, OTHER_CATEGORY.id);
      usedOther = true;
    }
  }
  if (usedOther) categories.push(OTHER_CATEGORY);

  return { categories, categoryOf };
}

/** How many relations touch each entity. */
function degreesOf(manifest: RagManifest): Map<string, number> {
  const degrees = new Map<string, number>();
  for (const entity of manifest.entities) degrees.set(entity.entity_id, 0);
  for (const relation of manifest.relations) {
    for (const id of [relation.source_entity_id, relation.target_entity_id]) {
      if (degrees.has(id)) degrees.set(id, (degrees.get(id) ?? 0) + 1);
    }
  }
  return degrees;
}

function normalize(value: number, min: number, max: number): number {
  return max > min ? (value - min) / (max - min) : 0.5;
}

/**
 * Project the manifest onto the graph the Knowledge Graph page renders.
 *
 * Two presentation choices worth knowing about:
 *
 * - **Node size is connectedness.** The manifest's own measure of an entity's
 *   size — how many extracted notes merged into it — is 1 for almost every
 *   entity, so it carries no signal. Relation count does, and matches what the
 *   page is for.
 * - **Edge weight is floored at 0.65.** The manifest grades a relation only by
 *   how many concept pairs evidenced it, which is 1 for ~97% of them. Mapped
 *   linearly, nearly every edge would land under the strength slider's 0.55
 *   default and the graph would open empty. The floor keeps every relation
 *   visible while the evidence count still orders them.
 *
 * @param newDocIds `doc_id`s from the job that just finished; entities drawn
 *                  from them get the "NEW" badge.
 */
export function manifestToGraph(manifest: RagManifest, newDocIds: string[] = []): ApiGraph {
  const entities = manifest.entities ?? [];
  const relations = manifest.relations ?? [];
  if (!entities.length) return { nodes: [], edges: [], categories: [] };

  const { categories, categoryOf } = buildCategories(entities);
  const degrees = degreesOf(manifest);
  const degreeValues = [...degrees.values()];
  const minDegree = Math.min(...degreeValues);
  const maxDegree = Math.max(...degreeValues);
  const fresh = new Set(newDocIds);

  const nodes: ApiGraphNode[] = entities.map((entity) => ({
    id: entity.entity_id,
    label: entity.title,
    category: categoryOf.get(entity.entity_id) ?? OTHER_CATEGORY.id,
    weight: normalize(degrees.get(entity.entity_id) ?? 0, minDegree, maxDegree),
    isNew: fresh.size > 0 && entity.source_doc_ids.some((id) => fresh.has(id)),
  }));

  const known = new Set(entities.map((entity) => entity.entity_id));
  const evidenceCounts = relations.map((r) => r.evidence_concept_ids?.length ?? 1);
  const minEvidence = evidenceCounts.length ? Math.min(...evidenceCounts) : 1;
  const maxEvidence = evidenceCounts.length ? Math.max(...evidenceCounts) : 1;

  const edges: ApiGraphEdge[] = relations
    .filter(
      (relation) =>
        known.has(relation.source_entity_id) &&
        known.has(relation.target_entity_id) &&
        relation.source_entity_id !== relation.target_entity_id,
    )
    .map((relation) => ({
      source: relation.source_entity_id,
      target: relation.target_entity_id,
      // Drawn directed source → target. Note that `related_to` is symmetric in
      // the manifest, so the arrow reflects the order the pair happened to be
      // stored in, not a claim that the relationship runs one way.
      type: 'unidirectional' as const,
      weight:
        0.65 +
        0.35 *
          normalize(relation.evidence_concept_ids?.length ?? 1, minEvidence, maxEvidence),
      label: titleCase((relation.relation_type ?? 'related_to').replace(/_/g, ' ')),
    }));

  return { nodes, edges, categories };
}

/**
 * entity id → category id, using the same assignment `manifestToGraph` makes.
 * Lets a note detail carry the colour its node already has on the graph.
 */
export function entityCategoryIndex(manifest: RagManifest): Map<string, string> {
  return buildCategories(manifest.entities ?? []).categoryOf;
}

/* ── Entity detail → note ─────────────────────────────────────────────────── */

function formatPages(pages: number[]): string {
  const sorted = [...new Set(pages)].sort((a, b) => a - b);
  if (!sorted.length) return '';
  if (sorted.length === 1) return `p. ${sorted[0]}`;
  const last = sorted[sorted.length - 1];
  const contiguous = sorted.every((page, i) => i === 0 || page === sorted[i - 1] + 1);
  return contiguous ? `pp. ${sorted[0]}–${last}` : `pp. ${sorted.join(', ')}`;
}

function firstSentence(text: string, max = 240): string {
  const trimmed = text.trim();
  const stop = trimmed.search(/[.!?](\s|$)/);
  const candidate = stop > 0 ? trimmed.slice(0, stop + 1) : trimmed;
  return candidate.length > max ? `${candidate.slice(0, max).trimEnd()}…` : candidate;
}

/**
 * Build the note the detail page renders.
 *
 * An entity can cluster several extracted notes, so the body is their
 * concatenation — headed by concept title when there is more than one, and
 * left bare when there is only one so a single note reads as prose.
 */
export function entityDetailToNote(
  detail: RagEntityDetail,
  category: string,
  pageImageUrl: (docId: string, pageNumber: number) => string,
): ApiNoteDetail {
  const concepts = detail.concepts ?? [];
  const content =
    concepts.length === 1
      ? concepts[0].body
      : concepts.map((c) => `## ${c.title}\n${c.body}`).join('\n\n');

  const files = [...new Set(concepts.map((c) => c.source_filename).filter(Boolean))];
  const pages = concepts.flatMap((c) => c.source_pages ?? []);

  return {
    id: detail.entity_id,
    title: detail.title,
    category,
    summary: concepts.length ? firstSentence(concepts[0].body) : '',
    content,
    sourceFile: files.join(', '),
    sourcePages: formatPages(pages),
    sourceExcerpt: detail.source_excerpt,
    pageImages: (detail.page_images ?? []).map((p) => ({
      url: pageImageUrl(p.doc_id, p.page_number),
      pageNumber: p.page_number,
      sourceFile: p.source_filename,
      width: p.width,
      height: p.height,
    })),
    relatedIds: (detail.related ?? []).map((r) => r.entity_id),
  };
}

/* ── Question answering ───────────────────────────────────────────────────── */

/** `RagAnswer` / `Citation` in `rag/schema.py`. */
export interface RagAnswerWire {
  question: string;
  answer: string;
  citations: {
    concept_id: string;
    title: string;
    source_doc_id: string;
    source_pages: number[];
    entity_id: string | null;
    distance: number | null;
    via_graph: boolean;
  }[];
  status: 'ok' | 'error';
  error: string | null;
  graph_expansion_note: string | null;
}

export function ragAnswerToApi(wire: RagAnswerWire): ApiAnswer {
  return {
    question: wire.question,
    answer: wire.answer,
    status: wire.status,
    error: wire.error ?? undefined,
    citations: (wire.citations ?? []).map((c) => ({
      conceptId: c.concept_id,
      title: c.title,
      sourceDocId: c.source_doc_id,
      sourcePages: c.source_pages ?? [],
      entityId: c.entity_id ?? undefined,
      viaGraph: Boolean(c.via_graph),
    })),
  };
}

/* ── Manifest → review cards ──────────────────────────────────────────────── */

function plural(count: number, singular: string, many = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : many}`;
}

/**
 * The entities this job contributed to, rendered as review cards.
 *
 * Note that the manifest carries entity *titles and tags* but not the body of
 * the underlying notes — that lives in the extractor output, which the API
 * does not expose. The cards therefore summarize structure rather than prose.
 */
export function manifestToNotes(manifest: RagManifest, docIds: string[]): ApiAtomicNote[] {
  const fromJob = new Set(docIds);
  const titles = new Map(manifest.entities.map((e) => [e.entity_id, e.title]));

  const neighbours = new Map<string, string[]>();
  for (const relation of manifest.relations) {
    const { source_entity_id: a, target_entity_id: b } = relation;
    if (!neighbours.has(a)) neighbours.set(a, []);
    if (!neighbours.has(b)) neighbours.set(b, []);
    neighbours.get(a)!.push(b);
    neighbours.get(b)!.push(a);
  }

  const selected = fromJob.size
    ? manifest.entities.filter((e) => e.source_doc_ids.some((id) => fromJob.has(id)))
    : manifest.entities;

  return selected.map((entity) => {
    const linked = (neighbours.get(entity.entity_id) ?? [])
      .map((id) => titles.get(id))
      .filter((title): title is string => Boolean(title));

    const body = [
      '## Tags',
      ...(entity.tags.length ? entity.tags.map((tag) => `- ${tag}`) : ['- (none)']),
      '',
      '## Connected entities',
      ...(linked.length ? linked.slice(0, 12).map((t) => `- ${t}`) : ['- (none yet)']),
      '',
      '## Source documents',
      ...entity.source_doc_ids.map((id) => `- ${id}`),
    ].join('\n');

    return {
      id: entity.entity_id,
      title: entity.title,
      summary: `Merged from ${plural(entity.member_concept_ids.length, 'extracted note')}, linked to ${plural(linked.length, 'other entity', 'other entities')}.`,
      content: body,
      tags: entity.tags,
    };
  });
}
