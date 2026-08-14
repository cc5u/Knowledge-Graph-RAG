import { useState, useRef, useCallback, useEffect, useMemo } from 'react';
import { backend, useGraphData, VIEW_H, VIEW_W } from '../api';
import type { ViewNode } from '../api';

/* Bidirectional edge colour — distinct solid blue */
const BI_COLOR  = '#3b82f6';   // vivid blue

/**
 * Hover polish for nodes — and deliberately NOT `all`.
 *
 * `cx`/`cy` on a circle and `x`/`y` on text are CSS-animatable geometry
 * properties, so a blanket `all` transition eases a dragged node toward the
 * cursor over the transition duration instead of putting it there. Every
 * property listed here is purely cosmetic; position is never transitioned.
 */
const NODE_TRANSITION =
  'r 0.18s ease, fill-opacity 0.18s ease, stroke 0.18s ease, stroke-width 0.18s ease, stroke-opacity 0.18s ease';
const NODE_LABEL_TRANSITION = 'fill 0.18s, font-size 0.18s, font-weight 0.18s';
/* Unidirectional edge colour */
const UNI_COLOR = '#a78bfa';   // violet

/**
 * Everything that differs between the two kinds of edge.
 *
 * Both draw as a single bezier path; only these constants change, so the
 * renderer below reads the table rather than repeating the same JSX twice.
 */
const EDGE_STYLE = {
  bidirectional: {
    curve: 0.22,
    color: BI_COLOR,
    width: { hover: 2.4, base: 1.6 },
    opacity: { dim: 0.07, hover: 1, base: 0.55 },
    dash: undefined,
    markerStart: { dim: 'url(#bi-arrow-start-dim)', base: 'url(#bi-arrow-start)' },
    markerEnd: { dim: 'url(#bi-arrow-end-dim)', base: 'url(#bi-arrow-end)' },
    glow: 'url(#glow-bi)',
  },
  unidirectional: {
    curve: 0.28,
    color: UNI_COLOR,
    width: { hover: 2.0, base: 1.2 },
    opacity: { dim: 0.05, hover: 0.95, base: 0.40 },
    dash: '5 4',
    markerStart: undefined,
    markerEnd: { dim: 'url(#uni-arrow-dim)', base: 'url(#uni-arrow-bright)' },
    glow: 'url(#glow-uni)',
  },
};

function bezier(x1:number, y1:number, x2:number, y2:number, curve=0.22) {
  const mx=(x1+x2)/2, my=(y1+y2)/2;
  const dx=x2-x1, dy=y2-y1, len=Math.sqrt(dx*dx+dy*dy)||1;
  const px=-dy/len*len*curve, py=dx/len*len*curve;
  /* label point: ~40% along the curve (closer to midpoint than endpoint) */
  const t = 0.5;
  const lx = (1-t)*(1-t)*x1 + 2*(1-t)*t*(mx+px) + t*t*x2;
  const ly = (1-t)*(1-t)*y1 + 2*(1-t)*t*(my+py) + t*t*y2;
  return { path:`M${x1} ${y1} Q${mx+px} ${my+py} ${x2} ${y2}`, lx, ly };
}


function hexR(h:string){return parseInt(h.slice(1,3),16)/255}
function hexG(h:string){return parseInt(h.slice(3,5),16)/255}
function hexB(h:string){return parseInt(h.slice(5,7),16)/255}

const zoomBtnStyle: React.CSSProperties = {
  display:'flex', alignItems:'center', justifyContent:'center',
  width:26, height:26, borderRadius:6,
  backgroundColor:'transparent', border:'none',
  color:'#64748b', cursor:'pointer',
  transition:'color 0.15s, background 0.15s',
};

const ZOOM_MIN = 0.2;
const ZOOM_MAX = 5;
const ZOOM_STEP = 1.3;

interface AiMsg { role: 'user' | 'ai'; text: string; }

/**
 * Starter prompts. Kept corpus-agnostic — the back-end answers from whatever
 * has actually been indexed, so topic-specific suggestions would mostly earn
 * an "I don't know".
 */
const SUGGESTED = [
  'What are the main topics in my notes?',
  'Summarize the key ideas so far',
  'How do these concepts relate to each other?',
  'What should I read first?',
];

export default function KnowledgeGraph({ onNoteClick }: { onNoteClick?: (id: string) => void }) {
  /* ── Data from the back-end ── */
  const { view, loading, error, refresh, newNoteIds, positions, setPositions } = useGraphData();

  /**
   * Dragged positions override the computed layout. Applying them here means
   * `nodeMap` — and so every edge and tooltip that reads through it — follows
   * a dragged node for free. They live in the graph context so the arrangement
   * survives opening a note and coming back.
   */
  const nodes = useMemo(
    () => view.nodes.map(n => {
      const moved = positions[n.id];
      return moved ? { ...n, x: moved.x, y: moved.y } : n;
    }),
    [view.nodes, positions],
  );
  const edges      = view.edges;
  const tagColors  = view.colors;
  const tagLabels  = view.labels;
  const categories = view.categories;

  /** SVG filter ids must be safe — index them instead of using category ids. */
  const filterIdOf = useCallback(
    (tag: string) => `glow-cat-${Math.max(0, categories.findIndex(c => c.id === tag))}`,
    [categories],
  );

  /** Notes added by the most recent upload — badged "NEW" in the graph. */
  const justAdded = useMemo(() => new Set(newNoteIds), [newNoteIds]);

  const nodeMap = useMemo(
    () => Object.fromEntries(nodes.map(n => [n.id, n])) as Record<string, ViewNode>,
    [nodes],
  );

  const [hovered, setHovered]     = useState<string|null>(null);
  const [hideTags, setHideTags]   = useState(new Set<string>());

  // AI assistant panel
  const [aiOpen, setAiOpen]       = useState(true);
  const [aiInput, setAiInput]     = useState('');
  const [aiMsgs, setAiMsgs]       = useState<AiMsg[]>([]);
  const [aiTyping, setAiTyping]   = useState(false);
  const aiEndRef = useRef<HTMLDivElement>(null);
  const askRef   = useRef<AbortController | null>(null);
  useEffect(() => () => askRef.current?.abort(), []);

  // Pan & zoom
  const [pan, setPan]           = useState({ x: 0, y: 0 });
  const [zoom, setZoom]         = useState(1);
  const [isDragging, setIsDragging] = useState(false);

  const svgRef      = useRef<SVGSVGElement>(null);
  const layerRef    = useRef<SVGGElement>(null);
  const isPanning   = useRef(false);
  const lastSvgPos  = useRef({ x: 0, y: 0 });

  // Convert a screen point to SVG viewBox coordinates
  const toSvgPt = (clientX: number, clientY: number) => {
    const svg = svgRef.current!;
    const pt = svg.createSVGPoint();
    pt.x = clientX; pt.y = clientY;
    return pt.matrixTransform(svg.getScreenCTM()!.inverse());
  };

  /**
   * Convert a screen point straight into node coordinates.
   *
   * Reading the CTM off the pan/zoom layer rather than the <svg> folds the
   * viewBox scale, the pan and the zoom into one matrix — so this stays exact
   * without re-deriving any of them by hand.
   */
  const toNodePt = (clientX: number, clientY: number) => {
    const svg = svgRef.current;
    const ctm = layerRef.current?.getScreenCTM();
    if (!svg || !ctm) return null;
    const pt = svg.createSVGPoint();
    pt.x = clientX; pt.y = clientY;
    return pt.matrixTransform(ctm.inverse());
  };

  // Node dragging — mutually exclusive with panning, since a mousedown on a
  // node stops propagation before the pan handler ever sees it.
  const draggingId = useRef<string | null>(null);
  const dragMoved  = useRef(false);
  const grabOffset = useRef({ x: 0, y: 0 });
  const pointer    = useRef({ x: 0, y: 0 });
  const dragOrigin = useRef({ x: 0, y: 0 });
  const dragFrame  = useRef<number | null>(null);

  /**
   * Put the node wherever the cursor is now, at most once per frame.
   *
   * A mouse emits moves faster than a graph this size can re-render, so acting
   * on every event queues work the browser never catches up on and the node
   * trails further behind the longer the drag lasts. Coalescing onto an
   * animation frame — and positioning from the *latest* pointer rather than a
   * running sum of deltas — keeps the node under the cursor even when frames
   * are dropped.
   */
  const flushDrag = useCallback(() => {
    dragFrame.current = null;
    const id = draggingId.current;
    if (!id) return;
    const p = toNodePt(pointer.current.x, pointer.current.y);
    if (!p) return;
    setPositions(prev => ({
      ...prev,
      [id]: { x: p.x + grabOffset.current.x, y: p.y + grabOffset.current.y },
    }));
  }, []);

  useEffect(() => () => {
    if (dragFrame.current !== null) cancelAnimationFrame(dragFrame.current);
  }, []);

  const onNodeMouseDown = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    e.preventDefault();
    const node = nodeMap[id];
    // Hold the grabbed point under the cursor rather than snapping the centre
    // to it, so a node picked up by its rim doesn't jump on the first move.
    const p = toNodePt(e.clientX, e.clientY);
    if (!node || !p) return;
    grabOffset.current = { x: node.x - p.x, y: node.y - p.y };
    pointer.current    = { x: e.clientX, y: e.clientY };
    dragOrigin.current = { x: e.clientX, y: e.clientY };
    draggingId.current = id;
    dragMoved.current  = false;
  };

  // Pan handlers
  const onSvgMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    // Skip if clicking directly on a node
    if ((e.target as Element).closest('[data-node]')) return;
    isPanning.current = true;
    setIsDragging(true);
    const pt = toSvgPt(e.clientX, e.clientY);
    lastSvgPos.current = { x: pt.x, y: pt.y };
    e.preventDefault();
  };

  const onSvgMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    // Dragging a node: record the pointer and let the frame do the work. This
    // branch must stay cheap — it runs on every one of ~120 events a second.
    if (draggingId.current) {
      pointer.current = { x: e.clientX, y: e.clientY };
      // A few pixels of jitter shouldn't turn a click into a drag.
      if (
        Math.abs(e.clientX - dragOrigin.current.x) > 3 ||
        Math.abs(e.clientY - dragOrigin.current.y) > 3
      ) dragMoved.current = true;
      if (dragFrame.current === null) dragFrame.current = requestAnimationFrame(flushDrag);
      return;
    }

    if (!isPanning.current) return;
    const pt = toSvgPt(e.clientX, e.clientY);
    const dx = pt.x - lastSvgPos.current.x;
    const dy = pt.y - lastSvgPos.current.y;
    lastSvgPos.current = { x: pt.x, y: pt.y };
    setPan(p => ({ x: p.x + dx, y: p.y + dy }));
  };

  const onSvgMouseUp = () => {
    isPanning.current = false;
    if (dragFrame.current !== null) {
      cancelAnimationFrame(dragFrame.current);
      dragFrame.current = null;
    }
    // The last scheduled frame may never have run — land on the final position.
    if (draggingId.current && dragMoved.current) flushDrag();
    draggingId.current = null;
    setIsDragging(false);
  };

  // Wheel zoom — centered on cursor
  const onWheel = useCallback((e: WheelEvent) => {
    e.preventDefault();
    const svg = svgRef.current;
    if (!svg) return;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX; pt.y = e.clientY;
    const svgPt = pt.matrixTransform(svg.getScreenCTM()!.inverse());

    const factor = e.deltaY > 0 ? 1 / 1.12 : 1.12;
    setZoom(prevZoom => {
      const newZoom = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, prevZoom * factor));
      setPan(prevPan => ({
        x: svgPt.x - (svgPt.x - prevPan.x) * (newZoom / prevZoom),
        y: svgPt.y - (svgPt.y - prevPan.y) * (newZoom / prevZoom),
      }));
      return newZoom;
    });
  }, []);

  // Attach wheel listener with { passive: false } to allow preventDefault
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [onWheel]);

  // Zoom buttons (centered on SVG viewport center)
  const zoomBy = (factor: number) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const pt = svg.createSVGPoint();
    pt.x = rect.left + rect.width / 2;
    pt.y = rect.top + rect.height / 2;
    const svgPt = pt.matrixTransform(svg.getScreenCTM()!.inverse());

    setZoom(prev => {
      const newZoom = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, prev * factor));
      setPan(prevPan => ({
        x: svgPt.x - (svgPt.x - prevPan.x) * (newZoom / prev),
        y: svgPt.y - (svgPt.y - prevPan.y) * (newZoom / prev),
      }));
      return newZoom;
    });
  };

  const resetView = () => { setPan({ x: 0, y: 0 }); setZoom(1); };

  const toggleTag = (tag: string) =>
    setHideTags(s => { const n=new Set(s); n.has(tag)?n.delete(tag):n.add(tag); return n; });

  /**
   * Ask the back-end. Generation runs an LLM over the corpus, so this is slow
   * — the typing indicator stays up for the whole round trip, and an in-flight
   * question is abandoned if another is asked or the page unmounts.
   */
  const sendAi = useCallback(async (text: string) => {
    const q = text.trim();
    if (!q) return;

    askRef.current?.abort();
    const controller = new AbortController();
    askRef.current = controller;

    setAiInput('');
    setAiMsgs(m => [...m, { role: 'user', text: q }]);
    setAiTyping(true);

    let reply: string;
    try {
      const res = await backend.askQuestion(q, { signal: controller.signal });
      reply = res.status === 'error'
        ? `I couldn't answer that — ${res.error ?? 'the question service reported a failure.'}`
        : res.answer.trim() || 'The back-end returned an empty answer.';
    } catch (err) {
      if (controller.signal.aborted) return;
      reply = err instanceof Error ? err.message : 'Could not reach the question service.';
    }
    if (controller.signal.aborted) return;

    setAiMsgs(m => [...m, { role: 'ai', text: reply }]);
    setAiTyping(false);
    setTimeout(() => aiEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 50);
  }, []);

  const connectedEdges = useCallback((id: string) =>
    edges.filter(e => e.src === id || e.tgt === id), [edges]);

  const connectedIds = hovered
    ? new Set(connectedEdges(hovered).flatMap(e => [e.src, e.tgt]))
    : null;

  const visibleNodes = useMemo(
    () => nodes.filter(n => !hideTags.has(n.tag)),
    [nodes, hideTags],
  );

  // What is visible depends on tags and weights, never on where a node sits.
  // Deriving these from `view.nodes` rather than the drag-adjusted `nodes`
  // keeps them referentially stable while a node is being dragged, so the edge
  // lists aren't rebuilt and re-filtered on every frame.
  const visibleNodeIds = useMemo(
    () => new Set(view.nodes.filter(n => !hideTags.has(n.tag)).map(n => n.id)),
    [view.nodes, hideTags],
  );
  const visibleEdges = useMemo(
    () => edges.filter(e => visibleNodeIds.has(e.src) && visibleNodeIds.has(e.tgt)),
    [edges, visibleNodeIds],
  );

  const edgesByKind = useMemo(() => {
    const bidirectional = visibleEdges.filter(e => e.type === 'bidirectional');
    const unidirectional = visibleEdges.filter(e => e.type === 'unidirectional');
    // SVG has no z-index, so document order is paint order. Concatenating in
    // this order keeps bidirectional edges beneath unidirectional ones, exactly
    // as they were when these rendered as two separate passes.
    return { bidirectional, unidirectional, ordered: [...bidirectional, ...unidirectional] };
  }, [visibleEdges]);

  return (
    <div style={{ display:'flex', width:'100%', height:'100%', overflow:'hidden' }}>
    <div className="graph-bg" style={{ position:'relative', flex:1, height:'100%', overflow:'hidden' }}>

      {/* ── Back-end state overlay: loading / error / empty ── */}
      {(loading || error || nodes.length === 0) && (
        <div style={{
          position:'absolute', inset:0, zIndex:30,
          display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', gap:14,
          backgroundColor:'rgba(9,14,28,0.82)', backdropFilter:'blur(3px)', textAlign:'center', padding:32,
        }}>
          {loading && (
            <>
              <svg width="26" height="26" viewBox="0 0 20 20" fill="none" style={{ animation:'spin 0.85s linear infinite' }}>
                <circle cx="10" cy="10" r="8" stroke="rgba(20,184,166,0.2)" strokeWidth="2.5"/>
                <path d="M10 2 A8 8 0 0 1 18 10" stroke="#14b8a6" strokeWidth="2.5" strokeLinecap="round"/>
              </svg>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:'#64748b' }}>
                Loading knowledge graph…
              </div>
            </>
          )}

          {!loading && error && (
            <>
              <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:700, color:'#fb7185' }}>
                Couldn’t load the knowledge graph
              </div>
              <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:11, color:'#64748b', maxWidth:460, lineHeight:1.6 }}>
                {error}
              </div>
              <button onClick={() => void refresh()} style={{
                marginTop:4, padding:'7px 16px', borderRadius:8, cursor:'pointer',
                backgroundColor:'rgba(20,184,166,0.1)', color:'#2dd4bf',
                border:'1px solid rgba(20,184,166,0.3)',
                fontFamily:"'Inter',sans-serif", fontSize:12, fontWeight:600,
              }}>Retry</button>
            </>
          )}

          {!loading && !error && nodes.length === 0 && (
            <>
              <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:16, fontWeight:700, color:'#e2e8f0' }}>
                No notes yet
              </div>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:'#64748b', maxWidth:400, lineHeight:1.6 }}>
                Head to <strong style={{ color:'#2dd4bf' }}>Upload Note</strong> and drop a PDF or scan — the
                extracted concepts will appear here as a graph.
              </div>
            </>
          )}
        </div>
      )}

      <svg
        ref={svgRef}
        width="100%" height="100%"
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        style={{ position:'absolute', inset:0, cursor: isDragging ? 'grabbing' : 'grab', userSelect:'none' }}
        preserveAspectRatio="xMidYMid meet"
        onMouseDown={onSvgMouseDown}
        onMouseMove={onSvgMouseMove}
        onMouseUp={onSvgMouseUp}
        onMouseLeave={onSvgMouseUp}
      >
        <defs>
          {/* Node glow filters */}
          {categories.map(({ id: tag, color }) => (
            <filter key={tag} id={filterIdOf(tag)} x="-80%" y="-80%" width="260%" height="260%">
              <feGaussianBlur in="SourceGraphic" stdDeviation="5" result="blur"/>
              <feColorMatrix in="blur" type="matrix"
                values={`0 0 0 0 ${hexR(color)} 0 0 0 0 ${hexG(color)} 0 0 0 0 ${hexB(color)} 0 0 0 0.8 0`}
                result="colored"/>
              <feMerge><feMergeNode in="colored"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
          ))}

          {/* Edge glow */}
          <filter id="glow-bi" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="2.5" result="blur"/>
            <feColorMatrix in="blur" type="matrix"
              values={`0 0 0 0 ${hexR(BI_COLOR)} 0 0 0 0 ${hexG(BI_COLOR)} 0 0 0 0 ${hexB(BI_COLOR)} 0 0 0 0.9 0`}
              result="colored"/>
            <feMerge><feMergeNode in="colored"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>
          <filter id="glow-uni" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="2" result="blur"/>
            <feColorMatrix in="blur" type="matrix"
              values={`0 0 0 0 ${hexR(UNI_COLOR)} 0 0 0 0 ${hexG(UNI_COLOR)} 0 0 0 0 ${hexB(UNI_COLOR)} 0 0 0 0.8 0`}
              result="colored"/>
            <feMerge><feMergeNode in="colored"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>

          {/* Arrowhead markers */}
          <marker id="uni-arrow-dim" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={UNI_COLOR} opacity="0.35"/>
          </marker>
          <marker id="uni-arrow-bright" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={UNI_COLOR} opacity="1"/>
          </marker>
          {/* Bidirectional: arrowhead for both ends */}
          <marker id="bi-arrow-start" markerWidth="7" markerHeight="7" refX="1" refY="3.5" orient="auto-start-reverse">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={BI_COLOR} opacity="1"/>
          </marker>
          <marker id="bi-arrow-end" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={BI_COLOR} opacity="1"/>
          </marker>
          <marker id="bi-arrow-start-dim" markerWidth="7" markerHeight="7" refX="1" refY="3.5" orient="auto-start-reverse">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={BI_COLOR} opacity="0.3"/>
          </marker>
          <marker id="bi-arrow-end-dim" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
            <path d="M0,0.5 L0,6.5 L6,3.5 z" fill={BI_COLOR} opacity="0.3"/>
          </marker>
        </defs>

        <g ref={layerRef} transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`} style={{ pointerEvents: isDragging ? 'none' : 'auto' }}>

        {/* ══ EDGES — styling per kind comes from EDGE_STYLE ══ */}
        {edgesByKind.ordered.map((e, i) => {
          const n1 = nodeMap[e.src], n2 = nodeMap[e.tgt];
          if (!n1 || !n2) return null;
          const s = EDGE_STYLE[e.type];
          const { path } = bezier(n1.x, n1.y, n2.x, n2.y, s.curve);
          const isHl = hovered && (e.src === hovered || e.tgt === hovered);
          const isDim = hovered && !isHl;

          return (
            <path
              key={`${e.type}-${i}`}
              d={path}
              fill="none"
              stroke={s.color}
              strokeWidth={isHl ? s.width.hover : s.width.base}
              strokeDasharray={isHl ? undefined : s.dash}
              opacity={isDim ? s.opacity.dim : isHl ? s.opacity.hover : s.opacity.base}
              markerStart={s.markerStart && (isDim ? s.markerStart.dim : s.markerStart.base)}
              markerEnd={isDim ? s.markerEnd.dim : s.markerEnd.base}
              filter={isHl ? s.glow : undefined}
              style={{ transition: 'opacity 0.2s, stroke-width 0.2s' }}
            />
          );
        })}

        {/* ══ NODES ══ */}
        {visibleNodes.map(n => {
          const isHov = hovered === n.id;
          const isConnected = connectedIds?.has(n.id);
          const isDimmed = hovered && !isHov && !isConnected;
          const color = tagColors[n.tag] ?? '#64748b';
          const glow = `url(#${filterIdOf(n.tag)})`;

          return (
            <g key={n.id}
              data-node="true"
              onMouseEnter={() => { if (!isPanning.current && !draggingId.current) setHovered(n.id); }}
              onMouseLeave={() => setHovered(null)}
              onMouseDown={e => onNodeMouseDown(e, n.id)}
              // A drag ends in a click too, so a moved node must not also open.
              onClick={() => {
                const moved = dragMoved.current;
                dragMoved.current = false;
                if (!isDragging && !moved) onNoteClick?.(n.id);
              }}
              style={{ cursor: draggingId.current === n.id ? 'grabbing' : 'grab' }}
            >
              {isHov && (
                <circle cx={n.x} cy={n.y} r={n.r+11} fill={color} opacity={0.12} filter={glow}/>
              )}
              <circle
                cx={n.x} cy={n.y} r={isHov ? n.r+2 : n.r}
                fill={color}
                fillOpacity={isDimmed ? 0.1 : isHov ? 1 : 0.82}
                stroke={isHov ? 'white' : color}
                strokeWidth={isHov ? 2 : 0.8}
                strokeOpacity={isDimmed ? 0.15 : isHov ? 0.9 : 0.5}
                filter={isHov ? glow : undefined}
                style={{ transition: NODE_TRANSITION }}
              />
              <circle cx={n.x} cy={n.y} r={n.r*0.35}
                fill="white" opacity={isDimmed ? 0.06 : isHov ? 0.9 : 0.55}
                style={{ transition:'opacity 0.18s' }}
              />
              <text
                x={n.x} y={n.y + n.r + 12}
                textAnchor="middle" dominantBaseline="middle"
                style={{
                  fontFamily:"'JetBrains Mono',monospace",
                  fontSize: isHov ? 9.5 : 8.5,
                  fill: isDimmed ? 'rgba(100,116,139,0.3)' : isHov ? 'white' : 'rgba(148,163,184,0.9)',
                  pointerEvents:'none', fontWeight: isHov ? '600' : '400',
                  transition: NODE_LABEL_TRANSITION,
                }}
              >{n.label}</text>
              {(n.isNew || justAdded.has(n.id)) && (
                <>
                  <rect x={n.x + n.r - 1} y={n.y - n.r - 12} width={26} height={12} rx={6} fill="#10b981"/>
                  <text x={n.x + n.r + 12} y={n.y - n.r - 6} textAnchor="middle" dominantBaseline="middle"
                    style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:7, fill:'white', fontWeight:'700', pointerEvents:'none' }}
                  >NEW</text>
                </>
              )}
            </g>
          );
        })}

        </g>
      </svg>

      {/* ── Tag legend (top-left) ── */}
      <div style={{ position:'absolute', top:20, left:20, display:'flex', flexDirection:'column', gap:5 }}>
        {categories.map(({ id: tag, label, color }) => {
          const count = visibleNodes.filter(n => n.tag === tag).length;
          const hidden = hideTags.has(tag);
          return (
            <div key={tag} style={{ display:'flex', alignItems:'center', gap:6, padding:'4px 9px', borderRadius:20, backgroundColor:'rgba(9,14,28,0.82)', border:`1px solid ${hidden ? 'rgba(51,65,85,0.25)' : color+'30'}`, backdropFilter:'blur(8px)', opacity: hidden ? 0.35 : 1, transition:'opacity 0.2s' }}>
              <div style={{ width:7, height:7, borderRadius:'50%', backgroundColor: color, opacity: hidden ? 0.3 : 1 }}/>
              <span style={{ fontFamily:"'Inter',sans-serif", fontSize:10, color }}>{label}</span>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'rgba(100,116,139,0.6)' }}>{count}</span>
            </div>
          );
        })}
      </div>

      {/* ── Zoom controls (top-center) ── */}
      <div style={{
        position:'absolute', top:20, left:'50%', transform:'translateX(-50%)',
        display:'flex', alignItems:'center', gap:2,
        padding:'4px 6px', borderRadius:10,
        backgroundColor:'rgba(9,14,28,0.88)', border:'1px solid rgba(51,65,85,0.45)',
        backdropFilter:'blur(12px)',
      }}>
        <button onClick={() => zoomBy(1/ZOOM_STEP)} title="Zoom out" style={zoomBtnStyle}>
          <svg width="12" height="12" viewBox="0 0 12 12"><line x1="2" y1="6" x2="10" y2="6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/></svg>
        </button>
        <div style={{
          minWidth:46, textAlign:'center',
          fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#94a3b8',
          padding:'0 6px',
        }}>
          {Math.round(zoom * 100)}%
        </div>
        <button onClick={() => zoomBy(ZOOM_STEP)} title="Zoom in" style={zoomBtnStyle}>
          <svg width="12" height="12" viewBox="0 0 12 12">
            <line x1="6" y1="2" x2="6" y2="10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/>
            <line x1="2" y1="6" x2="10" y2="6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/>
          </svg>
        </button>
        <div style={{ width:1, height:14, backgroundColor:'rgba(51,65,85,0.5)', margin:'0 2px' }}/>
        <button onClick={resetView} title="Reset view" style={zoomBtnStyle}>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
            <path d="M6 2a4 4 0 1 0 3.5 2M9.5 1v3h-3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
        </button>
      </div>

      {/* ── Hover tooltip ── */}
      {hovered && nodeMap[hovered] && (() => {
        const n = nodeMap[hovered];
        const hoveredEdges = connectedEdges(hovered).filter(e => visibleEdges.includes(e));
        const biConns  = hoveredEdges.filter(e => e.type === 'bidirectional');
        const uniOut   = hoveredEdges.filter(e => e.type === 'unidirectional' && e.src === hovered);
        const uniIn    = hoveredEdges.filter(e => e.type === 'unidirectional' && e.tgt === hovered);
        const color = tagColors[n.tag] ?? '#64748b';

        return (
          <div className="glass" style={{ position:'absolute', top:20, right:20, borderRadius:12, padding:'13px 15px', width:228, animation:'fadeInUp 0.2s ease' }}>
            <div style={{ display:'flex', alignItems:'center', gap:8, marginBottom:10 }}>
              <div style={{ width:10, height:10, borderRadius:'50%', backgroundColor:color, boxShadow:`0 0 8px ${color}` }}/>
              <div>
                <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:12, fontWeight:700, color:'#e2e8f0' }}>{n.label}</div>
                <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#475569', marginTop:1 }}>{tagLabels[n.tag] ?? n.tag}</div>
              </div>
            </div>

            {/* Counts row */}
            <div style={{ display:'flex', gap:5, marginBottom:10 }}>
              {biConns.length > 0 && (
                <div style={{ flex:1, padding:'5px 0', borderRadius:6, backgroundColor:`${BI_COLOR}18`, border:`1px solid ${BI_COLOR}30`, textAlign:'center' }}>
                  <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:15, fontWeight:700, color:BI_COLOR }}>{biConns.length}</div>
                  <div style={{ fontFamily:"'Inter',sans-serif", fontSize:8, color:'#475569', marginTop:1 }}>↔ peers</div>
                </div>
              )}
              {uniOut.length > 0 && (
                <div style={{ flex:1, padding:'5px 0', borderRadius:6, backgroundColor:`${UNI_COLOR}12`, border:`1px solid ${UNI_COLOR}25`, textAlign:'center' }}>
                  <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:15, fontWeight:700, color:UNI_COLOR }}>{uniOut.length}</div>
                  <div style={{ fontFamily:"'Inter',sans-serif", fontSize:8, color:'#475569', marginTop:1 }}>→ outgoing</div>
                </div>
              )}
              {uniIn.length > 0 && (
                <div style={{ flex:1, padding:'5px 0', borderRadius:6, backgroundColor:'rgba(51,65,85,0.3)', border:'1px solid rgba(51,65,85,0.4)', textAlign:'center' }}>
                  <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:15, fontWeight:700, color:'#94a3b8' }}>{uniIn.length}</div>
                  <div style={{ fontFamily:"'Inter',sans-serif", fontSize:8, color:'#475569', marginTop:1 }}>← incoming</div>
                </div>
              )}
            </div>

            {/* Connection list */}
            <div style={{ display:'flex', flexDirection:'column', gap:4 }}>
              {[...biConns, ...uniOut, ...uniIn].slice(0,6).map((e, i) => {
                const otherId = e.src === hovered ? e.tgt : e.src;
                const other = nodeMap[otherId];
                const isBi = e.type === 'bidirectional';
                const isOut = e.src === hovered;
                const sym = isBi ? '↔' : (isOut ? '→' : '←');
                const ec = isBi ? BI_COLOR : UNI_COLOR;
                return (
                  <div key={i} style={{ display:'flex', alignItems:'center', gap:5 }}>
                    <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:ec, flexShrink:0 }}>{sym}</span>
                    <span style={{ fontFamily:"'Inter',sans-serif", fontSize:10, color:'#64748b', flex:1 }}>{other?.label}</span>
                    <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:ec, opacity:0.7, flexShrink:0, maxWidth:72, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{e.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* ── Controls (bottom-left) ── */}
      <div className="glass" style={{ position:'absolute', bottom:24, left:24, borderRadius:14, padding:'16px 18px', width:272, animation:'fadeInUp 0.4s ease' }}>
        <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:11, fontWeight:700, color:'#94a3b8', marginBottom:14, letterSpacing:'0.04em', textTransform:'uppercase' }}>Graph Controls</div>

        {/* Tag category filters */}
        <div>
          <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#475569', letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:9 }}>Tag Categories</div>
          <div style={{ display:'flex', flexDirection:'column', gap:6 }}>
            {categories.map(({ id: tag, label, color }) => {
              const hidden = hideTags.has(tag);
              const count = nodes.filter(n => n.tag === tag).length;
              return (
                <button key={tag} onClick={() => toggleTag(tag)}
                  style={{ display:'flex', alignItems:'center', gap:9, background:'none', border:'none', cursor:'pointer', padding:0, textAlign:'left' }}
                >
                  <div style={{ width:14, height:14, borderRadius:3, flexShrink:0, backgroundColor: hidden ? 'transparent' : `${color}20`, border:`1.5px solid ${color}`, display:'flex', alignItems:'center', justifyContent:'center', transition:'all 0.15s' }}>
                    {!hidden && (
                      <svg width="9" height="9" viewBox="0 0 9 9" fill="none">
                        <path d="M1.5 4.5l2 2 4-4" stroke={color} strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round"/>
                      </svg>
                    )}
                  </div>
                  <div style={{ width:7, height:7, borderRadius:'50%', backgroundColor: hidden ? 'transparent' : color, border:`1.5px solid ${color}`, flexShrink:0, transition:'background 0.15s' }}/>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color: hidden ? '#334155' : '#94a3b8', flex:1, transition:'color 0.15s' }}>{label}</span>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color, opacity: hidden ? 0.25 : 0.75 }}>{count}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* ── Stats (bottom-right) ── */}
      <div style={{ position:'absolute', bottom:24, right:24, display:'flex', flexDirection:'column', gap:4, alignItems:'flex-end' }}>
        <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#334155' }}>
          {visibleNodes.length} notes · {visibleEdges.length} connections
        </div>
        <div style={{ display:'flex', gap:8 }}>
          <div style={{ display:'flex', alignItems:'center', gap:4 }}>
            <div style={{ width:16, height:2.5, borderRadius:2, backgroundColor:BI_COLOR }}/>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:BI_COLOR, opacity:0.8 }}>{edgesByKind.bidirectional.length} bidirectional</span>
          </div>
          <div style={{ display:'flex', alignItems:'center', gap:4 }}>
            <div style={{ width:16, height:2, borderRadius:2, backgroundColor:UNI_COLOR, opacity:0.7, backgroundImage:`repeating-linear-gradient(90deg, ${UNI_COLOR} 0px, ${UNI_COLOR} 4px, transparent 4px, transparent 7px)` }}/>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:UNI_COLOR, opacity:0.8 }}>{edgesByKind.unidirectional.length} unidirectional</span>
          </div>
        </div>
      </div>

      {/* ── Click-to-open hint ── */}
      <div style={{ position:'absolute', bottom:24, left:'50%', transform:'translateX(-50%)', fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'rgba(51,65,85,0.7)', pointerEvents:'none', letterSpacing:'0.04em' }}>
        Click any node to open note
      </div>

      {/* ── AI toggle button (floats over graph, right edge) ── */}
      {!aiOpen && (
        <button onClick={() => setAiOpen(true)}
          style={{ position:'absolute', top:'50%', right:0, transform:'translateY(-50%)', width:28, height:72, borderRadius:'8px 0 0 8px', backgroundColor:'rgba(99,102,241,0.15)', border:'1px solid rgba(99,102,241,0.35)', borderRight:'none', cursor:'pointer', display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', gap:4, transition:'background 0.15s' }}
          onMouseEnter={e => (e.currentTarget.style.backgroundColor = 'rgba(99,102,241,0.25)')}
          onMouseLeave={e => (e.currentTarget.style.backgroundColor = 'rgba(99,102,241,0.15)')}
        >
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
            <circle cx="6" cy="6" r="5" stroke="#818cf8" strokeWidth="1.2"/>
            <circle cx="6" cy="6" r="2" fill="#818cf8"/>
          </svg>
          <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:7, color:'#818cf8', writingMode:'vertical-rl', letterSpacing:'0.08em' }}>AI</span>
        </button>
      )}
    </div>

    {/* ══ AI ASSISTANT PANEL ══════════════════════════════════════════════ */}
    {aiOpen && (
      <div style={{ width:300, flexShrink:0, display:'flex', flexDirection:'column', borderLeft:'1px solid rgba(51,65,85,0.5)', backgroundColor:'rgba(10,14,28,0.97)', overflow:'hidden' }}>

        {/* Header */}
        <div style={{ flexShrink:0, display:'flex', alignItems:'center', gap:10, padding:'12px 14px', borderBottom:'1px solid rgba(51,65,85,0.4)' }}>
          <div style={{ width:28, height:28, borderRadius:8, background:'linear-gradient(135deg,#6366f1,#14b8a6)', display:'flex', alignItems:'center', justifyContent:'center', flexShrink:0 }}>
            <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
              <circle cx="6.5" cy="6.5" r="2.2" fill="white"/>
              <circle cx="6.5" cy="6.5" r="5.5" stroke="white" strokeWidth="0.9" opacity="0.4"/>
            </svg>
          </div>
          <div style={{ flex:1 }}>
            <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:12, fontWeight:700, color:'#e2e8f0' }}>Graph AI</div>
            <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#475569' }}>Ask about your knowledge</div>
          </div>
          <button onClick={() => setAiOpen(false)}
            style={{ background:'none', border:'none', cursor:'pointer', color:'#475569', padding:2, display:'flex', alignItems:'center', transition:'color 0.15s' }}
            onMouseEnter={e => (e.currentTarget.style.color = '#94a3b8')}
            onMouseLeave={e => (e.currentTarget.style.color = '#475569')}
          >
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
              <path d="M2 2l8 8M10 2L2 10" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"/>
            </svg>
          </button>
        </div>

        {/* Messages */}
        <div style={{ flex:1, overflowY:'auto', padding:'12px 14px', display:'flex', flexDirection:'column', gap:10 }}>

          {/* Welcome state */}
          {aiMsgs.length === 0 && !aiTyping && (
            <div style={{ display:'flex', flexDirection:'column', gap:8 }}>
              <div style={{ padding:'12px 12px', borderRadius:10, backgroundColor:'rgba(99,102,241,0.07)', border:'1px solid rgba(99,102,241,0.2)' }}>
                <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:12, fontWeight:700, color:'#e2e8f0', marginBottom:5 }}>Graph AI Assistant</div>
                <p style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:'#64748b', lineHeight:1.6, margin:0 }}>
                  Ask me anything about your knowledge graph — connections, patterns, missing links, or how concepts relate to each other.
                </p>
              </div>
              <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#334155', letterSpacing:'0.08em', marginTop:4 }}>SUGGESTED</div>
              {SUGGESTED.map(q => (
                <button key={q} onClick={() => void sendAi(q)}
                  style={{ textAlign:'left', padding:'8px 10px', borderRadius:8, backgroundColor:'rgba(17,24,39,0.8)', border:'1px solid rgba(51,65,85,0.4)', cursor:'pointer', fontFamily:"'Inter',sans-serif", fontSize:11, color:'#64748b', transition:'all 0.15s', lineHeight:1.4 }}
                  onMouseEnter={e => { e.currentTarget.style.borderColor = 'rgba(99,102,241,0.4)'; e.currentTarget.style.color = '#94a3b8'; }}
                  onMouseLeave={e => { e.currentTarget.style.borderColor = 'rgba(51,65,85,0.4)'; e.currentTarget.style.color = '#64748b'; }}
                >{q}</button>
              ))}
            </div>
          )}

          {/* Message thread */}
          {aiMsgs.map((m, i) => (
            <div key={i} style={{ display:'flex', flexDirection:'column', alignItems: m.role === 'user' ? 'flex-end' : 'flex-start', gap:3 }}>
              <div style={{ maxWidth:'90%', padding:'8px 10px', borderRadius: m.role === 'user' ? '10px 10px 2px 10px' : '10px 10px 10px 2px', backgroundColor: m.role === 'user' ? 'rgba(99,102,241,0.18)' : 'rgba(20,184,166,0.07)', border:`1px solid ${m.role === 'user' ? 'rgba(99,102,241,0.28)' : 'rgba(20,184,166,0.18)'}`, fontFamily:"'Inter',sans-serif", fontSize:11, color:'#94a3b8', lineHeight:1.6 }}>
                {m.text.split(/(\*\*[^*]+\*\*)/).map((part, j) =>
                  part.startsWith('**') && part.endsWith('**')
                    ? <strong key={j} style={{ color:'#e2e8f0', fontWeight:600 }}>{part.slice(2,-2)}</strong>
                    : part
                )}
              </div>
            </div>
          ))}

          {aiTyping && (
            <div style={{ display:'flex', alignItems:'center', gap:8, padding:'8px 10px', borderRadius:'10px 10px 10px 2px', backgroundColor:'rgba(20,184,166,0.07)', border:'1px solid rgba(20,184,166,0.18)', alignSelf:'flex-start' }}>
              {[0,1,2].map(d => (
                <div key={d} style={{ width:5, height:5, borderRadius:'50%', backgroundColor:'#14b8a6', animation:`pulse-dot 1.2s ease-in-out ${d*0.2}s infinite` }}/>
              ))}
            </div>
          )}
          <div ref={aiEndRef}/>
        </div>

        {/* Input */}
        <div style={{ flexShrink:0, borderTop:'1px solid rgba(51,65,85,0.4)', padding:'10px 12px' }}>
          <div style={{ display:'flex', alignItems:'flex-end', gap:8, padding:'7px 10px', borderRadius:10, backgroundColor:'rgba(17,24,39,0.9)', border:'1px solid rgba(51,65,85,0.5)', transition:'border-color 0.15s' }}
            onFocusCapture={e => (e.currentTarget.style.borderColor = 'rgba(99,102,241,0.4)')}
            onBlurCapture={e => (e.currentTarget.style.borderColor = 'rgba(51,65,85,0.5)')}
          >
            <textarea rows={1} placeholder="Ask about your graph…"
              value={aiInput}
              onChange={e => { setAiInput(e.target.value); e.target.style.height='auto'; e.target.style.height=Math.min(e.target.scrollHeight,80)+'px'; }}
              onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!aiTyping) void sendAi(aiInput); } }}
              style={{ flex:1, background:'none', border:'none', outline:'none', resize:'none', overflow:'hidden', fontFamily:"'Inter',sans-serif", fontSize:11, color:'#e2e8f0', lineHeight:1.5, caretColor:'#6366f1', minHeight:18, maxHeight:80 }}
            />
            <button onClick={() => void sendAi(aiInput)} disabled={!aiInput.trim() || aiTyping}
              style={{ width:24, height:24, borderRadius:6, flexShrink:0, display:'flex', alignItems:'center', justifyContent:'center', background: aiInput.trim() && !aiTyping ? 'linear-gradient(135deg,#6366f1,#14b8a6)' : 'rgba(51,65,85,0.3)', border:'none', cursor: aiInput.trim() && !aiTyping ? 'pointer' : 'default', transition:'all 0.15s' }}
            >
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                <path d="M1 5h8M5 1l4 4-4 4" stroke="white" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </button>
          </div>
        </div>
      </div>
    )}
    </div>
  );
}
