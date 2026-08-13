/**
 * Turns a raw {@link ApiGraph} from the back-end into the view model the
 * Knowledge Graph page renders: resolved category colours, node radii, and
 * layout coordinates.
 *
 * The back-end may omit `x` / `y` — in that case a deterministic radial tree
 * layout is computed here, so a server that only knows about concepts and
 * relationships never has to think about pixels.
 */

import type { ApiCategory, ApiGraph, EdgeType } from './types';

/**
 * Viewport the graph is drawn into (drives the SVG `viewBox`).
 *
 * Deliberately larger than the pane it renders into: the SVG scales to fit, so
 * a roomier coordinate space means nodes end up further apart relative to their
 * own size, which is what stops a few hundred notes reading as one blob.
 */
export const VIEW_W = 1600;
export const VIEW_H = 1000;

/** Every note is drawn the same size — the graph ranks nothing by radius. */
export const NODE_RADIUS = 9;

/** Keeps the laid-out graph clear of the viewport edges. */
const MARGIN = 60;

/** Colours handed out to categories the back-end didn't colour itself. */
const FALLBACK_PALETTE = [
  '#14b8a6', '#6366f1', '#f59e0b', '#f43f5e',
  '#0ea5e9', '#a855f7', '#84cc16', '#ec4899',
];

export interface ViewNode {
  id: string;
  label: string;
  /** Category id — kept as `tag` to match the existing component vocabulary. */
  tag: string;
  x: number;
  y: number;
  r: number;
  isNew?: boolean;
}

export interface ViewEdge {
  src: string;
  tgt: string;
  w: number;
  type: EdgeType;
  label: string;
}

export interface ViewGraph {
  nodes: ViewNode[];
  edges: ViewEdge[];
  /** Ordered category list, every entry guaranteed to have a colour. */
  categories: Required<ApiCategory>[];
  colors: Record<string, string>;
  labels: Record<string, string>;
}

export const EMPTY_VIEW_GRAPH: ViewGraph = {
  nodes: [], edges: [], categories: [], colors: {}, labels: {},
};

function titleCase(id: string): string {
  return id
    .replace(/[-_]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/* ── Radial tree layout ───────────────────────────────────────────────────── */

/** Gap between consecutive rings, before the whole graph is fitted. */
const RING_GAP = 130;
/** Minimum arc distance between two nodes sharing a ring. */
const RING_CROWDING = 46;
/** Clearance between separate components once packed. */
const COMPONENT_GAP = 70;

type Point = { x: number; y: number };

function adjacencyOf(graph: ApiGraph, known: Set<string>): Map<string, string[]> {
  const adjacency = new Map<string, string[]>(
    graph.nodes.map((node) => [node.id, [] as string[]]),
  );
  const seen = new Set<string>();
  for (const edge of graph.edges) {
    const { source, target } = edge;
    if (source === target) continue;
    if (!known.has(source) || !known.has(target)) continue;
    // Parallel edges would otherwise inflate a node's apparent branching.
    const key = source < target ? `${source}|${target}` : `${target}|${source}`;
    if (seen.has(key)) continue;
    seen.add(key);
    adjacency.get(source)!.push(target);
    adjacency.get(target)!.push(source);
  }
  // Stable neighbour order keeps the layout identical across reloads.
  for (const list of adjacency.values()) list.sort();
  return adjacency;
}

/**
 * Lay one connected component out as a radial tree around (0, 0).
 *
 * The graph is not a tree — it has cycles — so a breadth-first spanning tree
 * supplies the hierarchy: depth becomes the ring, and each node gets an
 * angular wedge in proportion to how many leaves sit beneath it. Edges outside
 * the spanning tree still draw, as chords across the rings.
 */
function layoutComponent(
  members: string[],
  adjacency: Map<string, string[]>,
): Map<string, Point> {
  const positions = new Map<string, Point>();
  if (members.length === 1) {
    positions.set(members[0], { x: 0, y: 0 });
    return positions;
  }

  // The busiest node makes the most natural hub; ties break on id so the
  // choice — and therefore the whole layout — stays deterministic.
  const root = members.reduce((best, id) => {
    const a = adjacency.get(id)!.length;
    const b = adjacency.get(best)!.length;
    return a > b || (a === b && id < best) ? id : best;
  }, members[0]);

  const depth = new Map<string, number>([[root, 0]]);
  const children = new Map<string, string[]>([[root, []]]);
  const order: string[] = [root];

  for (let head = 0; head < order.length; head++) {
    const id = order[head];
    for (const next of adjacency.get(id)!) {
      if (depth.has(next)) continue;
      depth.set(next, depth.get(id)! + 1);
      children.set(next, []);
      children.get(id)!.push(next);
      order.push(next);
    }
  }

  // Leaf counts, computed leaves-first so a parent can sum its children.
  const leaves = new Map<string, number>();
  for (let i = order.length - 1; i >= 0; i--) {
    const id = order[i];
    const kids = children.get(id)!;
    leaves.set(
      id,
      kids.length === 0 ? 1 : kids.reduce((sum, k) => sum + leaves.get(k)!, 0),
    );
  }

  // Ring radii: far enough out that everything at that depth fits around the
  // circumference without crowding, and never tighter than RING_GAP.
  const perDepth = new Map<number, number>();
  for (const d of depth.values()) perDepth.set(d, (perDepth.get(d) ?? 0) + 1);
  const maxDepth = Math.max(...depth.values());
  const radii: number[] = [0];
  for (let d = 1; d <= maxDepth; d++) {
    const needed = ((perDepth.get(d) ?? 1) * RING_CROWDING) / (2 * Math.PI);
    radii[d] = Math.max(radii[d - 1] + RING_GAP, needed);
  }

  // Hand the root the full circle, then split each wedge among the children.
  const wedge = new Map<string, [number, number]>([[root, [0, Math.PI * 2]]]);
  positions.set(root, { x: 0, y: 0 });
  for (const id of order) {
    const [from, to] = wedge.get(id)!;
    const kids = children.get(id)!;
    if (kids.length === 0) continue;
    const total = kids.reduce((sum, k) => sum + leaves.get(k)!, 0) || 1;
    let cursor = from;
    for (const kid of kids) {
      const span = ((to - from) * leaves.get(kid)!) / total;
      wedge.set(kid, [cursor, cursor + span]);
      const angle = cursor + span / 2;
      const r = radii[depth.get(kid)!];
      positions.set(kid, { x: Math.cos(angle) * r, y: Math.sin(angle) * r });
      cursor += span;
    }
  }

  return positions;
}

/** Distance from a component's origin out to its outermost node. */
function boundingRadius(positions: Map<string, Point>): number {
  let max = 0;
  for (const p of positions.values()) max = Math.max(max, Math.hypot(p.x, p.y));
  return max + NODE_RADIUS;
}

/**
 * Place components so none collide, biggest first at the centre.
 *
 * Candidate centres are swept along rings of increasing radius and the first
 * clear one wins, which tucks small fragments into the space around the main
 * structure instead of pushing everything outward.
 */
function packComponents(sizes: number[]): Point[] {
  const placed: { x: number; y: number; r: number }[] = [];
  const centres: Point[] = [];

  for (const radius of sizes) {
    let chosen: Point | null = null;
    for (let ring = 0; !chosen && ring < 400; ring++) {
      const R = ring * (RING_GAP / 2);
      const steps = ring === 0 ? 1 : Math.max(12, Math.ceil((2 * Math.PI * R) / 40));
      for (let s = 0; s < steps; s++) {
        const angle = (s / steps) * Math.PI * 2;
        const x = Math.cos(angle) * R;
        const y = Math.sin(angle) * R;
        const clear = placed.every(
          (p) => Math.hypot(x - p.x, y - p.y) >= p.r + radius + COMPONENT_GAP,
        );
        if (clear) { chosen = { x, y }; break; }
      }
    }
    const centre = chosen ?? { x: 0, y: 0 };
    placed.push({ x: centre.x, y: centre.y, r: radius });
    centres.push(centre);
  }
  return centres;
}

/** Scale and centre a finished layout so it fills the viewport. */
function fitToViewport(pos: Map<string, Point>, fill = 1): void {
  if (pos.size === 0) return;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const p of pos.values()) {
    minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
    minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
  }
  const spanX = maxX - minX;
  const spanY = maxY - minY;
  const availX = (VIEW_W - MARGIN * 2) * fill;
  const availY = (VIEW_H - MARGIN * 2) * fill;
  const scale = Math.min(
    spanX > 1 ? availX / spanX : Infinity,
    spanY > 1 ? availY / spanY : Infinity,
  );
  if (!Number.isFinite(scale)) {
    // A single node, or every node stacked: just centre the lot.
    for (const p of pos.values()) { p.x = VIEW_W / 2; p.y = VIEW_H / 2; }
    return;
  }
  const offsetX = (VIEW_W - spanX * scale) / 2;
  const offsetY = (VIEW_H - spanY * scale) / 2;
  for (const p of pos.values()) {
    p.x = offsetX + (p.x - minX) * scale;
    p.y = offsetY + (p.y - minY) * scale;
  }
}

/**
 * Radial tree layout. Nodes carrying explicit `x`/`y` are honoured as authored
 * and only fitted to the viewport; everything else is arranged around a hub.
 */
function computeLayout(graph: ApiGraph): Map<string, Point> {
  const pos = new Map<string, Point>();
  const ids = graph.nodes.map((node) => node.id);
  const known = new Set(ids);

  const pinned = new Set<string>();
  for (const node of graph.nodes) {
    if (typeof node.x === 'number' && typeof node.y === 'number') {
      pos.set(node.id, { x: node.x, y: node.y });
      pinned.add(node.id);
    }
  }
  // A fully pre-positioned graph (the demo seed) is authored against its own
  // coordinate space, so fit it rather than trusting the raw numbers.
  if (pinned.size === ids.length) {
    fitToViewport(pos);
    return pos;
  }

  const adjacency = adjacencyOf(graph, known);

  // Split into connected components, largest first.
  const seen = new Set<string>();
  const components: string[][] = [];
  for (const id of ids) {
    if (seen.has(id)) continue;
    const queue = [id];
    seen.add(id);
    const members: string[] = [];
    for (let head = 0; head < queue.length; head++) {
      const current = queue[head];
      members.push(current);
      for (const next of adjacency.get(current)!) {
        if (seen.has(next)) continue;
        seen.add(next);
        queue.push(next);
      }
    }
    components.push(members);
  }
  components.sort((a, b) => b.length - a.length || a[0].localeCompare(b[0]));

  const laid = components.map((members) => layoutComponent(members, adjacency));
  const centres = packComponents(laid.map(boundingRadius));

  laid.forEach((component, i) => {
    const centre = centres[i];
    for (const [id, p] of component) {
      pos.set(id, { x: p.x + centre.x, y: p.y + centre.y });
    }
  });

  // Leave the separation pass a little slack to work in.
  fitToViewport(pos, 0.94);
  separateOverlaps(pos, ids, pinned);
  return pos;
}

/**
 * Push apart any pair still closer than a node's own footprint.
 *
 * Two leaves hanging off the same hub are pulled together as hard as the
 * repulsion pushes them apart, and can settle overlapping. The forces treat
 * nodes as points and have no notion of the radius they're drawn at, so this
 * runs afterwards as a hard constraint rather than another force.
 */
function separateOverlaps(
  pos: Map<string, { x: number; y: number }>,
  ids: string[],
  pinned: Set<string>,
): void {
  const minDist = NODE_RADIUS * 2 + 10;
  const n = ids.length;

  for (let pass = 0; pass < 60; pass++) {
    let collided = false;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = pos.get(ids[i])!;
        const b = pos.get(ids[j])!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let d = Math.sqrt(dx * dx + dy * dy);
        if (d >= minDist) continue;
        if (d < 0.01) {
          // Coincident: separate along a stable, index-derived direction.
          dx = ((i * 31 + j * 17) % 11) - 5;
          dy = ((i * 13 + j * 23) % 11) - 5;
          d = Math.sqrt(dx * dx + dy * dy) || 1;
        }
        collided = true;
        const push = (minDist - d) / 2;
        const ux = (dx / d) * push;
        const uy = (dy / d) * push;
        if (!pinned.has(ids[i])) {
          a.x = Math.max(MARGIN, Math.min(VIEW_W - MARGIN, a.x + ux));
          a.y = Math.max(MARGIN, Math.min(VIEW_H - MARGIN, a.y + uy));
        }
        if (!pinned.has(ids[j])) {
          b.x = Math.max(MARGIN, Math.min(VIEW_W - MARGIN, b.x - ux));
          b.y = Math.max(MARGIN, Math.min(VIEW_H - MARGIN, b.y - uy));
        }
      }
    }
    if (!collided) break;
  }
}

/** Build the render-ready graph. Safe to call with `undefined`/partial data. */
export function toViewGraph(graph: ApiGraph | null | undefined): ViewGraph {
  if (!graph || !Array.isArray(graph.nodes) || graph.nodes.length === 0) {
    return EMPTY_VIEW_GRAPH;
  }

  const nodeIds = new Set(graph.nodes.map((n) => n.id));

  // Categories: whatever the back-end declared, plus any referenced by a node.
  const declared = graph.categories ?? [];
  const seen = new Map<string, ApiCategory>();
  for (const c of declared) seen.set(c.id, c);
  for (const node of graph.nodes) {
    if (!seen.has(node.category)) {
      seen.set(node.category, { id: node.category, label: titleCase(node.category) });
    }
  }

  const categories: Required<ApiCategory>[] = [...seen.values()].map((c, i) => ({
    id: c.id,
    label: c.label || titleCase(c.id),
    color: c.color || FALLBACK_PALETTE[i % FALLBACK_PALETTE.length],
  }));

  const colors = Object.fromEntries(categories.map((c) => [c.id, c.color]));
  const labels = Object.fromEntries(categories.map((c) => [c.id, c.label]));

  const pos = computeLayout(graph);

  const nodes: ViewNode[] = graph.nodes.map((node) => {
    const p = pos.get(node.id) ?? { x: VIEW_W / 2, y: VIEW_H / 2 };
    return {
      id: node.id,
      label: node.label,
      tag: node.category,
      x: p.x,
      y: p.y,
      r: NODE_RADIUS,
      isNew: node.isNew,
    };
  });

  const edges: ViewEdge[] = graph.edges
    .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target) && e.source !== e.target)
    .map((e) => ({
      src: e.source,
      tgt: e.target,
      w: typeof e.weight === 'number' ? e.weight : 0.5,
      type: e.type === 'unidirectional' ? 'unidirectional' : 'bidirectional',
      label: e.label ?? '',
    }));

  return { nodes, edges, categories, colors, labels };
}
