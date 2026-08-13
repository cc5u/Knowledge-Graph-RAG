import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import {
  API_BASE_URL,
  UPLOAD_LIMITS,
  fileBadge,
  fileBadgeColor,
  formatBytes,
  isBackendConfigured,
  partitionFiles,
  useEased,
  useGraphData,
  useUploadJob,
} from '../api';
import type {
  ApiNoteDecision,
  ApiProposedConnection,
  ApiUploadMetadata,
  EdgeType,
  RejectedFile,
} from '../api';

/* Categories offered before any graph exists (first ever upload). */
const DEFAULT_CATEGORIES = [
  { id: 'neuroscience', label: 'Neuroscience',     color: '#14b8a6' },
  { id: 'learning',     label: 'Learning Methods', color: '#6366f1' },
  { id: 'psychology',   label: 'Psychology',       color: '#f59e0b' },
  { id: 'health',       label: 'Health & Sleep',   color: '#f43f5e' },
];

const EDGE_LABELS = ['Extends', 'Prerequisite of', 'Sub-concept', 'Contradicts', 'Supports', 'Causal', 'Mutual Causality'];

interface Connection {
  id: number;
  noteId: string;
  type: EdgeType;
  direction: 'to' | 'from';
  label: string;
}

const C = {
  bg:       '#090e1c',
  sidebar:  '#0a1020',
  card:     '#111827',
  border:   'rgba(51,65,85,0.55)',
  teal:     '#14b8a6',
  tealDim:  '#2dd4bf',
  indigo:   '#6366f1',
  indigoDim:'#818cf8',
  emerald:  '#10b981',
  rose:     '#f43f5e',
  amber:    '#f59e0b',
  text:     '#e2e8f0',
  muted:    '#64748b',
  subtle:   '#94a3b8',
};

type Stage = 'idle' | 'configure' | 'uploading' | 'processing' | 'splitting' | 'review' | 'complete' | 'error';

/** Review-stage note: the back-end's atomic note plus the user's verdict. */
interface ReviewNote {
  id: string;
  title: string;
  summary: string;
  content: string;
  tags: string[];
  category?: string;
  status: 'pending' | 'approved' | 'rejected';
}

const BI_COLOR  = '#3b82f6';
const UNI_COLOR = '#a78bfa';

function Spinner({ size=16, color='#14b8a6', thickness=2 }: { size?: number; color?: string; thickness?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none"
      style={{ animation:'spin 0.85s linear infinite', flexShrink:0 }}
    >
      <circle cx="10" cy="10" r="8" stroke={color + '30'} strokeWidth={thickness + 1}/>
      <path d="M10 2 A8 8 0 0 1 18 10" stroke={color} strokeWidth={thickness} strokeLinecap="round"/>
    </svg>
  );
}

/** Small file-type tile used on the file cards. */
function FileTile({ name, w=36, h=44 }: { name: string; w?: number; h?: number }) {
  const color = fileBadgeColor(name);
  return (
    <div style={{
      width:w, height:h, borderRadius:6, flexShrink:0,
      backgroundColor:`${color}1a`, border:`1px solid ${color}40`,
      display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center',
    }}>
      <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:7, fontWeight:700, color }}>
        {fileBadge(name)}
      </span>
    </div>
  );
}

export default function OCRPipeline({ onUploadComplete, onReviewStateChange }: {
  onUploadComplete?: () => void;
  onReviewStateChange?: (info: { pendingCount: number } | null) => void;
}) {
  const { view, applyGraph, refresh, markNewNotes, newNoteIds } = useGraphData();
  const job = useUploadJob();

  /* ── Selected files ── */
  const [files, setFiles]         = useState<File[]>([]);
  const [rejected, setRejected]   = useState<RejectedFile[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  /* ── Configure step ── */
  const [noteTitle, setNoteTitle]         = useState('');
  const [selectedTags, setSelectedTags]   = useState<string[]>([]);
  const [connections, setConnections]     = useState<Connection[]>([]);
  const [showTagMenu, setShowTagMenu]     = useState(false);
  const [showLabelMenu, setShowLabelMenu] = useState<number | null>(null);
  const nextConnId = useRef(0);

  /* ── Review step ── */
  const [reviewNotes, setReviewNotes] = useState<ReviewNote[]>([]);
  const [expandedCard, setExpandedCard] = useState<string | null>(null);
  const [editingCard, setEditingCard]   = useState<string | null>(null);
  const [editTitle, setEditTitle]       = useState('');

  /* ── Completion ── */
  const [showToast, setShowToast]           = useState(false);
  const [toastDismissed, setToastDismissed] = useState(false);
  const [graphAnimated, setGraphAnimated]   = useState(false);
  const [summary, setSummary]               = useState({ pages: 0, notes: 0, connections: 0 });
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const categories = view.categories.length ? view.categories : DEFAULT_CATEGORIES;
  const existingNotes = useMemo(
    () => [...view.nodes].sort((a, b) => a.label.localeCompare(b.label)),
    [view.nodes],
  );

  /* ── Stage is derived from the job's phase ─────────────────────────────── */
  const stage: Stage =
    job.phase === 'uploading'   ? 'uploading' :
    job.phase === 'parsing'     ? 'processing' :
    job.phase === 'extracting'  ? 'splitting' :
    job.phase === 'ready'       ? 'review' :
    job.phase === 'committing'  ? 'review' :
    job.phase === 'done'        ? 'complete' :
    job.phase === 'error'       ? 'error' :
    files.length > 0            ? 'configure' : 'idle';

  /* Smooth the coarse server-side numbers between polls. */
  const uploadPct  = useEased(job.uploadProgress);
  const splitPct   = useEased(job.phase === 'extracting' ? (job.status?.progress ?? 0) : 0);
  const pagesTotal = job.status?.pagesTotal ?? 0;
  const pagesParsed = useEased(job.status?.pagesParsed ?? 0, 0.2);

  const totalBytes = files.reduce((sum, f) => sum + f.size, 0);
  const segments   = Math.max(1, files.length);
  const currentChunk = Math.max(1, Math.ceil((uploadPct / 100) * segments));

  /* ── File selection ─────────────────────────────────────────────────────── */
  const acceptFiles = useCallback((incoming: FileList | File[] | null) => {
    if (!incoming) return;
    // De-duplicate before partitioning so repeats don't eat the file budget.
    const seen = new Set(files.map(f => `${f.name}:${f.size}`));
    const fresh = Array.from(incoming).filter(f => !seen.has(`${f.name}:${f.size}`));

    const { accepted, rejected: bad } = partitionFiles(fresh, files.length);
    setRejected(bad);
    if (accepted.length === 0) return;

    const merged = [...files, ...accepted];
    setFiles(merged);
    setNoteTitle(t => t || merged[0].name.replace(/\.[^.]+$/, ''));
  }, [files]);

  const removeFile = useCallback((index: number) => {
    setFiles(prev => prev.filter((_, i) => i !== index));
  }, []);

  const openFilePicker = useCallback(() => fileInputRef.current?.click(), []);

  /* ── Upload ─────────────────────────────────────────────────────────────── */
  const startUpload = useCallback(() => {
    const metadata: ApiUploadMetadata = {
      title: noteTitle.trim() || undefined,
      categories: selectedTags,
      connections: connections.map<ApiProposedConnection>(c => ({
        noteId: c.noteId,
        type: c.type,
        direction: c.direction,
        label: c.label,
      })),
    };
    void job.start(files, metadata);
  }, [connections, files, job, noteTitle, selectedTags]);

  /* Notes come back from the back-end → seed the review list. */
  useEffect(() => {
    if (job.phase !== 'ready') return;
    setReviewNotes(job.notes.map(n => ({
      id: n.id,
      title: n.title,
      summary: n.summary,
      content: n.content,
      tags: n.tags ?? [],
      category: n.category,
      status: 'pending',
    })));
  }, [job.phase, job.notes]);

  /* ── Commit the user's decisions ────────────────────────────────────────── */
  const commitReview = useCallback(async () => {
    const decisions: ApiNoteDecision[] = reviewNotes.map(n => ({
      id: n.id,
      approved: n.status !== 'rejected',
      title: n.title,
    }));

    const kept = decisions.filter(d => d.approved).length;
    const res = await job.commit(decisions);
    if (!res) return;   // error surfaces through job.error

    if (res.graph) applyGraph(res.graph);
    else await refresh();

    // Back-ends may signal the new notes either way round.
    const addedIds = res.noteIds
      ?? (res.graph?.nodes ?? []).filter(n => n.isNew).map(n => n.id);
    markNewNotes(addedIds);

    const added = new Set(addedIds);
    const linkCount = (res.graph?.edges ?? []).filter(
      e => added.has(e.source) || added.has(e.target),
    ).length;

    setSummary({ pages: pagesTotal, notes: addedIds.length || kept, connections: linkCount });
    setShowToast(true);
    setToastDismissed(false);
    setTimeout(() => setGraphAnimated(true), 250);
    toastTimer.current = setTimeout(() => setToastDismissed(true), 7000);
    onUploadComplete?.();
  }, [applyGraph, job, markNewNotes, onUploadComplete, pagesTotal, refresh, reviewNotes]);

  /* ── Reset ──────────────────────────────────────────────────────────────── */
  const reset = useCallback(() => {
    if (toastTimer.current) clearTimeout(toastTimer.current);
    job.reset();
    setFiles([]);
    setRejected([]);
    setNoteTitle('');
    setSelectedTags([]);
    setConnections([]);
    setReviewNotes([]);
    setExpandedCard(null);
    setEditingCard(null);
    setShowToast(false);
    setToastDismissed(false);
    setGraphAnimated(false);
    if (fileInputRef.current) fileInputRef.current.value = '';
  }, [job]);

  const cancelUpload = useCallback(() => {
    job.cancel();
  }, [job]);

  useEffect(() => () => { if (toastTimer.current) clearTimeout(toastTimer.current); }, []);

  /* ── Configure helpers ──────────────────────────────────────────────────── */
  const addConnection = useCallback(() => {
    const available = existingNotes.find(n => !connections.some(c => c.noteId === n.id));
    if (!available) return;
    setConnections(prev => [...prev, {
      id: nextConnId.current++,
      noteId: available.id,
      type: 'bidirectional',
      direction: 'to',
      label: 'Extends',
    }]);
  }, [connections, existingNotes]);

  const updateConnection = useCallback((id: number, patch: Partial<Connection>) => {
    setConnections(prev => prev.map(c => c.id === id ? { ...c, ...patch } : c));
  }, []);

  const removeConnection = useCallback((id: number) => {
    setConnections(prev => prev.filter(c => c.id !== id));
  }, []);

  const toggleTag = useCallback((tagId: string) => {
    setSelectedTags(prev => prev.includes(tagId) ? prev.filter(t => t !== tagId) : [...prev, tagId]);
  }, []);

  /* Report review state to parent so it can intercept navigation */
  useEffect(() => {
    if (stage === 'review') {
      onReviewStateChange?.({ pendingCount: reviewNotes.filter(n => n.status === 'pending').length });
    } else {
      onReviewStateChange?.(null);
    }
  }, [stage, reviewNotes, onReviewStateChange]);

  /* ── Mini graph shown on completion: the new notes and their neighbours ─── */
  const preview = useMemo(() => {
    if (newNoteIds.length === 0) return null;
    const isNew = new Set(newNoteIds);
    const edges = view.edges.filter(e => isNew.has(e.src) || isNew.has(e.tgt));
    const ids = new Set<string>(newNoteIds);
    for (const e of edges) { ids.add(e.src); ids.add(e.tgt); }
    const nodes = view.nodes.filter(n => ids.has(n.id));
    if (nodes.length === 0) return null;

    const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const spanX = Math.max(1, maxX - minX), spanY = Math.max(1, maxY - minY);
    const s = Math.min(370 / spanX, 250 / spanY, 1.1);
    const offX = (470 - spanX * s) / 2;
    const offY = (350 - spanY * s) / 2;

    const at = (id: string) => {
      const n = nodes.find(nd => nd.id === id)!;
      return { x: offX + (n.x - minX) * s, y: offY + (n.y - minY) * s };
    };

    return {
      nodes: nodes.map(n => ({
        ...at(n.id),
        id: n.id,
        r: Math.max(8, n.r * 0.8),
        color: view.colors[n.tag] ?? C.muted,
        label: n.label,
        isNew: isNew.has(n.id),
      })),
      edges: edges.map(e => ({ ...e, a: at(e.src), b: at(e.tgt), isNew: isNew.has(e.src) || isNew.has(e.tgt) })),
    };
  }, [newNoteIds, view]);

  /* Library sidebar counts, straight from the graph. */
  const folderCounts = useMemo(() => categories.map(cat => ({
    ...cat,
    notes: view.nodes.filter(n => n.tag === cat.id),
  })), [categories, view.nodes]);
  const activeFolder = folderCounts.find(f => f.id === selectedTags[0]) ?? folderCounts[0];

  return (
    <div style={{ position:'relative', display:'flex', flexDirection:'column', height:'100%', backgroundColor:C.bg, overflow:'hidden' }}>

      {/* Hidden native picker — the drop zone and "browse" both trigger it. */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={UPLOAD_LIMITS.accept}
        style={{ display:'none' }}
        onChange={e => { acceptFiles(e.target.files); e.target.value = ''; }}
      />

      {/* ══ IDLE ══════════════════════════════════════════════════════════ */}
      {stage === 'idle' && (
        <div style={{ flex:1, display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', padding:40 }}>
          <div style={{ marginBottom:32, textAlign:'center' }}>
            <h1 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:24, fontWeight:800, color:C.text, letterSpacing:'-0.025em', margin:'0 0 8px' }}>
              Upload Note
            </h1>
            <p style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:C.muted, margin:0 }}>
              Drop a PDF, image, or handwritten scan — AI extracts and structures your content
            </p>
          </div>

          <div
            onDragOver={e => { e.preventDefault(); setIsDragging(true); }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={e => { e.preventDefault(); setIsDragging(false); acceptFiles(e.dataTransfer.files); }}
            onClick={openFilePicker}
            style={{
              width:'100%', maxWidth:560, padding:'52px 40px', borderRadius:18,
              border:`2px dashed ${isDragging ? C.teal : 'rgba(51,65,85,0.5)'}`,
              backgroundColor: isDragging ? 'rgba(20,184,166,0.05)' : 'rgba(13,22,41,0.7)',
              display:'flex', flexDirection:'column', alignItems:'center', gap:18,
              cursor:'pointer', transition:'all 0.2s',
              boxShadow: isDragging ? '0 0 0 4px rgba(20,184,166,0.12), 0 0 40px rgba(20,184,166,0.08)' : 'none',
            }}
          >
            <div style={{ width:64, height:64, borderRadius:16, background:'linear-gradient(135deg, rgba(20,184,166,0.15), rgba(99,102,241,0.12))', border:'1px solid rgba(20,184,166,0.25)', display:'flex', alignItems:'center', justifyContent:'center' }}>
              <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
                <path d="M14 20V12M14 12l-4 4M14 12l4 4" stroke={C.teal} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M8 22H6a4 4 0 0 1-4-4v-2a4 4 0 0 1 4-4h1M20 22h2a4 4 0 0 0 4-4v-2a4 4 0 0 0-4-4h-1" stroke={C.teal} strokeWidth="1.8" strokeLinecap="round"/>
                <path d="M10 8a4 4 0 0 1 8 0" stroke={C.teal} strokeWidth="1.8" strokeLinecap="round"/>
              </svg>
            </div>
            <div style={{ textAlign:'center' }}>
              <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:700, color:C.subtle, marginBottom:6 }}>
                {isDragging ? 'Release to upload' : 'Drop files here or click to browse'}
              </div>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.muted }}>
                PDF, PNG, JPG, HEIC · up to {formatBytes(UPLOAD_LIMITS.maxFileBytes)} each · {UPLOAD_LIMITS.maxFiles} files max
              </div>
            </div>
            <div style={{ display:'flex', gap:6, flexWrap:'wrap', justifyContent:'center' }}>
              {UPLOAD_LIMITS.acceptedExtensions.map(e => e.toUpperCase()).map(fmt => (
                <span key={fmt} style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, padding:'3px 8px', borderRadius:4, backgroundColor:'rgba(30,41,59,0.9)', color:C.muted, border:'1px solid rgba(51,65,85,0.4)' }}>{fmt}</span>
              ))}
            </div>
          </div>

          {rejected.length > 0 && (
            <div style={{ marginTop:16, width:'100%', maxWidth:560, display:'flex', flexDirection:'column', gap:5 }}>
              {rejected.map(r => (
                <div key={r.name} style={{ display:'flex', alignItems:'center', gap:8, padding:'7px 12px', borderRadius:8, backgroundColor:'rgba(244,63,94,0.07)', border:'1px solid rgba(244,63,94,0.25)' }}>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:'#fb7185', flex:1, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{r.name}</span>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'rgba(251,113,133,0.75)' }}>{r.reason}</span>
                </div>
              ))}
            </div>
          )}

          <div style={{ marginTop:18, fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'rgba(51,65,85,0.7)' }}>
            {isBackendConfigured
              ? `Sending to ${API_BASE_URL}`
              : 'No back-end configured — running against the local mock (set VITE_API_BASE_URL to connect)'}
          </div>
        </div>
      )}

      {/* ══ CONFIGURE ════════════════════════════════════════════════════ */}
      {stage === 'configure' && (
        <div style={{ flex:1, overflowY:'auto', padding:'32px 40px', display:'flex', flexDirection:'column', alignItems:'center' }}
          onClick={() => { setShowTagMenu(false); setShowLabelMenu(null); }}>
          <div style={{ width:'100%', maxWidth:600 }}>

            {/* Header */}
            <div style={{ marginBottom:24 }}>
              <h2 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:20, fontWeight:800, color:C.text, margin:'0 0 6px', letterSpacing:'-0.02em' }}>
                Configure Note
              </h2>
              <p style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.muted, margin:0 }}>
                Set tags and relationships before uploading
              </p>
            </div>

            {/* File cards */}
            <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:12 }}>
              {files.map((file, i) => (
                <div key={`${file.name}-${i}`} style={{ display:'flex', alignItems:'center', gap:12, padding:'12px 16px', borderRadius:10, backgroundColor:'rgba(13,22,41,0.9)', border:`1px solid ${C.border}` }}>
                  <FileTile name={file.name}/>
                  <div style={{ flex:1, minWidth:0 }}>
                    <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, fontWeight:600, color:C.text, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{file.name}</div>
                    <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.muted, marginTop:2 }}>{formatBytes(file.size)}</div>
                  </div>
                  <button onClick={() => removeFile(i)} style={{ background:'none', border:'none', cursor:'pointer', color:C.muted, fontSize:16, lineHeight:1, padding:4 }}>×</button>
                </div>
              ))}
            </div>

            {/* Add more files */}
            <button onClick={openFilePicker} style={{
              width:'100%', marginBottom:20, padding:'8px 14px', borderRadius:9, cursor:'pointer',
              backgroundColor:'transparent', border:`1px dashed ${C.border}`,
              color:C.muted, fontFamily:"'Inter',sans-serif", fontSize:12,
            }}>+ Add another file</button>

            {rejected.length > 0 && (
              <div style={{ marginBottom:20, fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#fb7185' }}>
                Skipped: {rejected.map(r => `${r.name} (${r.reason})`).join(' · ')}
              </div>
            )}

            {/* ── Section: Note Title ── */}
            <div style={{ marginBottom:20 }}>
              <label style={labelSt}>Note Title</label>
              <input
                value={noteTitle}
                onChange={e => setNoteTitle(e.target.value)}
                placeholder="Title for this source document"
                style={{
                  width:'100%', padding:'9px 12px', borderRadius:8,
                  backgroundColor:'rgba(15,22,40,0.9)', border:`1px solid ${C.border}`,
                  color:C.text, fontFamily:"'Inter',sans-serif", fontSize:13, fontWeight:500,
                  outline:'none', boxSizing:'border-box',
                  transition:'border-color 0.15s',
                }}
                onFocus={e => (e.currentTarget.style.borderColor = C.teal + '80')}
                onBlur={e => (e.currentTarget.style.borderColor = C.border)}
              />
            </div>

            {/* ── Section: Tags ── */}
            <div style={{ marginBottom:24 }}>
              <label style={labelSt}>Tags</label>
              <div style={{ display:'flex', flexWrap:'wrap', gap:7, alignItems:'center', position:'relative' }} onClick={e => e.stopPropagation()}>
                {selectedTags.map(tagId => {
                  const tag = categories.find(t => t.id === tagId);
                  if (!tag) return null;
                  return (
                    <span key={tagId} style={{
                      display:'inline-flex', alignItems:'center', gap:5,
                      padding:'4px 10px', borderRadius:99,
                      backgroundColor: tag.color + '1a', border:`1px solid ${tag.color}44`,
                      fontFamily:"'JetBrains Mono',monospace", fontSize:10, color: tag.color,
                    }}>
                      <span style={{ width:5, height:5, borderRadius:'50%', backgroundColor: tag.color, flexShrink:0 }}/>
                      {tag.label}
                      <button onClick={() => toggleTag(tagId)} style={{ background:'none', border:'none', cursor:'pointer', color: tag.color, padding:0, lineHeight:1, fontSize:13, opacity:0.7, display:'flex', alignItems:'center' }}>×</button>
                    </span>
                  );
                })}

                {/* Add tag button */}
                {selectedTags.length < categories.length && (
                  <div style={{ position:'relative' }}>
                    <button
                      onClick={() => setShowTagMenu(v => !v)}
                      style={{
                        display:'inline-flex', alignItems:'center', gap:5,
                        padding:'4px 10px', borderRadius:99, cursor:'pointer',
                        backgroundColor:'transparent', border:`1px dashed ${C.border}`,
                        color:C.muted, fontFamily:"'JetBrains Mono',monospace", fontSize:10,
                      }}
                    >+ Add Tag</button>
                    {showTagMenu && (
                      <div style={{
                        position:'absolute', top:'calc(100% + 6px)', left:0, zIndex:100,
                        backgroundColor:'rgba(12,18,35,0.98)', border:`1px solid ${C.border}`,
                        borderRadius:8, padding:4, minWidth:160,
                        boxShadow:'0 8px 32px rgba(0,0,0,0.5)',
                      }}>
                        {categories.filter(t => !selectedTags.includes(t.id)).map(tag => (
                          <button key={tag.id} onClick={() => { toggleTag(tag.id); setShowTagMenu(false); }} style={{
                            display:'flex', alignItems:'center', gap:8, width:'100%',
                            padding:'7px 10px', borderRadius:5, cursor:'pointer',
                            background:'none', border:'none', textAlign:'left',
                            color:C.subtle, fontFamily:"'Inter',sans-serif", fontSize:12,
                            transition:'background 0.1s',
                          }}
                          onMouseEnter={e => (e.currentTarget.style.backgroundColor='rgba(51,65,85,0.3)')}
                          onMouseLeave={e => (e.currentTarget.style.backgroundColor='transparent')}
                          >
                            <span style={{ width:8, height:8, borderRadius:'50%', backgroundColor: tag.color, flexShrink:0 }}/>
                            {tag.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* ── Section: Connections ── */}
            <div style={{ marginBottom:28 }}>
              <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:10 }}>
                <label style={{ ...labelSt, margin:0 }}>Connections to Existing Notes</label>
                <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted }}>
                  {connections.length} link{connections.length !== 1 ? 's' : ''}
                </span>
              </div>

              <div style={{ display:'flex', flexDirection:'column', gap:8 }}>
                {connections.map(conn => {
                  const note = existingNotes.find(n => n.id === conn.noteId);
                  const isBi = conn.type === 'bidirectional';
                  const edgeColor = isBi ? BI_COLOR : UNI_COLOR;
                  const noteColor = note ? (view.colors[note.tag] ?? C.subtle) : C.subtle;
                  return (
                    <div key={conn.id} style={{
                      padding:'12px 14px', borderRadius:10,
                      backgroundColor:'rgba(13,22,41,0.85)',
                      border:`1px solid ${edgeColor}30`,
                      display:'flex', flexDirection:'column', gap:10,
                    }}>
                      {/* Row 1: Note selector + Edge type toggle */}
                      <div style={{ display:'flex', alignItems:'center', gap:8 }}>
                        <div style={{ flex:1, position:'relative' }}>
                          <select
                            value={conn.noteId}
                            onChange={e => updateConnection(conn.id, { noteId: e.target.value })}
                            style={{
                              width:'100%', padding:'6px 10px', borderRadius:7,
                              backgroundColor:'rgba(17,24,39,0.9)', border:`1px solid ${C.border}`,
                              color: noteColor,
                              fontFamily:"'Inter',sans-serif", fontSize:12, fontWeight:500,
                              cursor:'pointer', outline:'none', appearance:'none',
                            }}
                          >
                            {existingNotes.map(n => (
                              <option key={n.id} value={n.id}>{n.label}</option>
                            ))}
                          </select>
                        </div>

                        {/* Edge type toggle */}
                        <div style={{ display:'flex', borderRadius:7, overflow:'hidden', border:`1px solid ${C.border}`, flexShrink:0 }}>
                          {(['bidirectional','unidirectional'] as const).map(t => (
                            <button key={t} onClick={() => updateConnection(conn.id, { type: t })} style={{
                              padding:'5px 10px', cursor:'pointer', border:'none',
                              backgroundColor: conn.type === t ? (t === 'bidirectional' ? BI_COLOR + '22' : UNI_COLOR + '22') : 'transparent',
                              color: conn.type === t ? (t === 'bidirectional' ? BI_COLOR : UNI_COLOR) : C.muted,
                              fontFamily:"'JetBrains Mono',monospace", fontSize:9,
                              transition:'all 0.15s',
                            }}>
                              {t === 'bidirectional' ? '↔ Bi' : '→ Uni'}
                            </button>
                          ))}
                        </div>

                        <button onClick={() => removeConnection(conn.id)} style={{ background:'none', border:'none', cursor:'pointer', color:C.muted, fontSize:16, lineHeight:1, padding:'2px 4px', flexShrink:0 }}>×</button>
                      </div>

                      {/* Row 2: Direction (uni only) + Label */}
                      <div style={{ display:'flex', alignItems:'center', gap:8 }}>
                        {!isBi && (
                          <div style={{ display:'flex', borderRadius:6, overflow:'hidden', border:`1px solid ${C.border}`, flexShrink:0 }}>
                            {(['to','from'] as const).map(d => (
                              <button key={d} onClick={() => updateConnection(conn.id, { direction: d })} style={{
                                padding:'4px 8px', cursor:'pointer', border:'none',
                                backgroundColor: conn.direction === d ? UNI_COLOR + '22' : 'transparent',
                                color: conn.direction === d ? UNI_COLOR : C.muted,
                                fontFamily:"'JetBrains Mono',monospace", fontSize:9,
                                transition:'all 0.15s',
                              }}>
                                {d === 'to' ? `→ To` : `← From`}
                              </button>
                            ))}
                          </div>
                        )}

                        {/* Relationship label */}
                        <div style={{ flex:1, position:'relative' }} onClick={e => e.stopPropagation()}>
                          <input
                            value={conn.label}
                            onChange={e => updateConnection(conn.id, { label: e.target.value })}
                            onFocus={() => setShowLabelMenu(conn.id)}
                            placeholder="Relationship label…"
                            style={{
                              width:'100%', padding:'5px 10px', borderRadius:6,
                              backgroundColor:'rgba(17,24,39,0.9)', border:`1px solid ${C.border}`,
                              color:C.subtle, fontFamily:"'JetBrains Mono',monospace", fontSize:10,
                              outline:'none', boxSizing:'border-box',
                            }}
                            onBlur={() => setTimeout(() => setShowLabelMenu(null), 120)}
                          />
                          {showLabelMenu === conn.id && (
                            <div style={{
                              position:'absolute', top:'calc(100% + 4px)', left:0, right:0, zIndex:200,
                              backgroundColor:'rgba(12,18,35,0.98)', border:`1px solid ${C.border}`,
                              borderRadius:7, overflow:'hidden',
                              boxShadow:'0 6px 24px rgba(0,0,0,0.5)',
                            }}>
                              {EDGE_LABELS.map(lbl => (
                                <button key={lbl} onMouseDown={() => { updateConnection(conn.id, { label: lbl }); setShowLabelMenu(null); }} style={{
                                  display:'block', width:'100%', textAlign:'left',
                                  padding:'7px 12px', background:'none', border:'none', cursor:'pointer',
                                  color:C.subtle, fontFamily:"'JetBrains Mono',monospace", fontSize:10,
                                  transition:'background 0.1s',
                                }}
                                onMouseEnter={e => (e.currentTarget.style.backgroundColor='rgba(51,65,85,0.35)')}
                                onMouseLeave={e => (e.currentTarget.style.backgroundColor='transparent')}
                                >{lbl}</button>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* Preview pill */}
                        <div style={{
                          padding:'3px 8px', borderRadius:99, flexShrink:0,
                          backgroundColor: edgeColor + '18', border:`1px solid ${edgeColor}35`,
                          fontFamily:"'JetBrains Mono',monospace", fontSize:9,
                          color: edgeColor, whiteSpace:'nowrap',
                        }}>
                          {isBi ? `↔ ${conn.label}` : conn.direction === 'to' ? `→ ${conn.label}` : `← ${conn.label}`}
                        </div>
                      </div>

                      {/* Context row: note tag */}
                      <div style={{ display:'flex', alignItems:'center', gap:6 }}>
                        <span style={{ width:6, height:6, borderRadius:'50%', backgroundColor: noteColor, flexShrink:0 }}/>
                        <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted }}>{note ? (view.labels[note.tag] ?? note.tag) : '—'}</span>
                        <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'rgba(51,65,85,0.6)' }}>·</span>
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:10, color:C.muted, flex:1, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{note?.label}</span>
                      </div>
                    </div>
                  );
                })}

                {/* Add connection */}
                {connections.length < existingNotes.length && (
                  <button onClick={addConnection} style={{
                    display:'flex', alignItems:'center', justifyContent:'center', gap:7,
                    padding:'9px 14px', borderRadius:9, cursor:'pointer',
                    backgroundColor:'transparent', border:`1px dashed ${C.border}`,
                    color:C.muted, fontFamily:"'Inter',sans-serif", fontSize:12,
                    transition:'border-color 0.15s, color 0.15s',
                  }}
                  onMouseEnter={e => { e.currentTarget.style.borderColor=C.teal+'60'; e.currentTarget.style.color=C.tealDim; }}
                  onMouseLeave={e => { e.currentTarget.style.borderColor=C.border; e.currentTarget.style.color=C.muted; }}
                  >
                    <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
                      <line x1="6.5" y1="1" x2="6.5" y2="12" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"/>
                      <line x1="1" y1="6.5" x2="12" y2="6.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"/>
                    </svg>
                    Add Connection
                  </button>
                )}
              </div>
            </div>

            {/* Start upload */}
            <button onClick={startUpload} style={{
              width:'100%', padding:'12px 20px', borderRadius:10,
              cursor:'pointer', border:'none',
              background:`linear-gradient(135deg, ${C.teal}, ${C.indigo})`,
              color:'white', fontFamily:"'Plus Jakarta Sans',sans-serif",
              fontSize:13, fontWeight:700, letterSpacing:'-0.01em',
              boxShadow:'0 0 28px rgba(20,184,166,0.25)',
              transition:'opacity 0.15s, box-shadow 0.15s',
            }}
            onMouseEnter={e => { e.currentTarget.style.opacity='0.9'; e.currentTarget.style.boxShadow='0 0 40px rgba(20,184,166,0.38)'; }}
            onMouseLeave={e => { e.currentTarget.style.opacity='1'; e.currentTarget.style.boxShadow='0 0 28px rgba(20,184,166,0.25)'; }}
            >
              Upload {files.length} file{files.length !== 1 ? 's' : ''} · {formatBytes(totalBytes)} →
            </button>

          </div>
        </div>
      )}

      {/* ══ UPLOADING ═════════════════════════════════════════════════════ */}
      {stage === 'uploading' && (
        <div style={{ flex:1, display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', padding:40 }}>
          <div style={{ width:'100%', maxWidth:560 }}>

            {/* File card */}
            <div style={{ padding:'20px 22px', borderRadius:14, backgroundColor:'rgba(13,22,41,0.9)', border:'1px solid rgba(51,65,85,0.5)', marginBottom:16 }}>
              <div style={{ display:'flex', alignItems:'flex-start', gap:14 }}>
                <FileTile name={files[0]?.name ?? ''} w={44} h={52}/>
                <div style={{ flex:1, minWidth:0 }}>
                  <div style={{ fontFamily:"'Inter',sans-serif", fontSize:13, fontWeight:600, color:C.text, marginBottom:6, wordBreak:'break-all' }}>
                    {files.length === 1 ? files[0]?.name : `${files.length} files`}
                  </div>
                  <div style={{ display:'flex', gap:14, flexWrap:'wrap' }}>
                    {[
                      ['Size', formatBytes(totalBytes)],
                      ['Files', String(files.length)],
                      ['Tags', selectedTags.length ? selectedTags.map(t => categories.find(c => c.id === t)?.label ?? t).join(', ') : '—'],
                    ].map(([k, v]) => (
                      <div key={k} style={{ display:'flex', gap:5 }}>
                        <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.muted }}>{k}:</span>
                        <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color: k === 'Tags' ? C.teal : C.subtle }}>{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <Spinner size={20} color={C.teal}/>
              </div>
            </div>

            {/* Progress card */}
            <div style={{ padding:'20px 22px', borderRadius:14, backgroundColor:'rgba(13,22,41,0.9)', border:'1px solid rgba(51,65,85,0.5)' }}>
              <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:10 }}>
                <div style={{ display:'flex', alignItems:'center', gap:8 }}>
                  <Spinner size={14} color={C.teal} thickness={1.5}/>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle }}>
                    Sending file <strong style={{ color:C.teal }}>{currentChunk}</strong> of {segments} to the server…
                  </span>
                </div>
                <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:16, fontWeight:700, color:C.teal }}>{Math.round(uploadPct)}%</span>
              </div>

              {/* Linear progress bar */}
              <div style={{ height:10, borderRadius:10, backgroundColor:'rgba(17,24,39,0.9)', overflow:'hidden', marginBottom:10, position:'relative' }}>
                <div style={{
                  height:'100%', borderRadius:10,
                  width:`${uploadPct}%`,
                  background:`linear-gradient(90deg, ${C.teal}, ${C.tealDim}, ${C.indigo})`,
                  transition:'width 0.12s linear',
                  boxShadow:`0 0 14px rgba(20,184,166,0.45)`,
                }}/>
              </div>

              {/* File segments */}
              <div style={{ display:'flex', gap:3, marginBottom:16 }}>
                {Array.from({ length:segments }).map((_, i) => {
                  const done   = i < currentChunk - 1;
                  const active = i === currentChunk - 1;
                  return (
                    <div key={i} style={{
                      flex:1, height:4, borderRadius:2,
                      backgroundColor: done ? C.teal : active ? C.teal + '80' : 'rgba(30,41,59,0.9)',
                      transition:'background-color 0.3s',
                      boxShadow: active ? '0 0 6px rgba(20,184,166,0.5)' : 'none',
                    }}/>
                  );
                })}
              </div>

              <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between' }}>
                <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.muted }}>
                  {formatBytes(totalBytes * (uploadPct / 100))} of {formatBytes(totalBytes)} sent
                </span>
                <button
                  onClick={cancelUpload}
                  style={{ padding:'5px 14px', borderRadius:6, fontSize:11, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor:'pointer', backgroundColor:'rgba(244,63,94,0.1)', color:'#fb7185', border:'1px solid rgba(244,63,94,0.3)', transition:'all 0.15s' }}
                  onMouseEnter={e => { e.currentTarget.style.backgroundColor='rgba(244,63,94,0.18)'; e.currentTarget.style.borderColor='rgba(244,63,94,0.5)'; }}
                  onMouseLeave={e => { e.currentTarget.style.backgroundColor='rgba(244,63,94,0.1)'; e.currentTarget.style.borderColor='rgba(244,63,94,0.3)'; }}
                >Cancel Upload</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ══ PROCESSING + COMPLETE ═════════════════════════════════════════ */}
      {(stage === 'processing' || stage === 'complete') && (
        <div style={{ flex:1, display:'flex', overflow:'hidden' }}>

          {/* ── Mini sidebar ── */}
          <div style={{ width:272, flexShrink:0, borderRight:`1px solid ${C.border}`, backgroundColor:C.sidebar, display:'flex', flexDirection:'column' }}>
            <div style={{ padding:'12px 14px', borderBottom:`1px solid ${C.border}`, flexShrink:0 }}>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, fontWeight:600, color:C.muted, letterSpacing:'0.12em', textTransform:'uppercase' }}>Library</span>
            </div>
            <div style={{ flex:1, overflowY:'auto', padding:'10px 0' }}>

              {/* Active folder */}
              {activeFolder && (
                <div>
                  <div style={{ display:'flex', alignItems:'center', gap:7, padding:'6px 12px' }}>
                    <svg width="13" height="11" viewBox="0 0 13 11" fill="none">
                      <path d="M1 2.5h11v7H1V2.5zm0 0V1.5h3.5l1 1H1z" fill={`${activeFolder.color}22`} stroke={activeFolder.color} strokeWidth="0.8" strokeLinejoin="round"/>
                    </svg>
                    <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, fontWeight:600, color:C.subtle, flex:1 }}>{activeFolder.label}</span>
                    <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:activeFolder.color, backgroundColor:`${activeFolder.color}1a`, padding:'1px 5px', borderRadius:3 }}>{activeFolder.notes.length}</span>
                  </div>

                  <div style={{ borderLeft:`1px solid ${activeFolder.color}33`, marginLeft:14 }}>
                    {activeFolder.notes.slice(0, 4).map(note => (
                      <div key={note.id} style={{ display:'flex', alignItems:'center', gap:5, padding:'4px 10px', borderLeft:'2px solid transparent' }}>
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none"><rect x="1" y="1" width="8" height="8" rx="1.2" stroke={C.muted} strokeWidth="0.9" strokeOpacity="0.35"/></svg>
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:'rgba(71,85,105,0.55)', overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{note.label}</span>
                      </div>
                    ))}

                    {/* ── Placeholder / active new note ── */}
                    <div style={{ margin:'4px 6px 4px 0', padding:'9px 10px', borderRadius:8, backgroundColor: stage === 'complete' ? 'rgba(20,184,166,0.06)' : 'rgba(20,184,166,0.04)', border:`1px dashed ${stage === 'complete' ? C.teal : 'rgba(20,184,166,0.28)'}`, transition:'all 0.5s' }}>
                      <div style={{ display:'flex', alignItems:'center', gap:7, marginBottom: stage === 'processing' ? 7 : 0 }}>
                        {stage === 'complete' ? (
                          <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                            <rect x="1" y="1" width="8" height="8" rx="1.2" stroke={C.teal} strokeWidth="0.9"/>
                            <line x1="3" y1="3.8" x2="7" y2="3.8" stroke={C.teal} strokeWidth="0.7"/>
                            <line x1="3" y1="5.5" x2="6" y2="5.5" stroke={C.teal} strokeWidth="0.7"/>
                          </svg>
                        ) : (
                          <Spinner size={12} color={C.teal} thickness={1.4}/>
                        )}
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, fontWeight: stage === 'complete' ? 500 : 400, color: stage === 'complete' ? C.tealDim : 'rgba(148,163,184,0.42)', flex:1, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap', transition:'color 0.5s' }}>
                          {noteTitle || files[0]?.name || 'New note'}
                        </span>
                        {stage === 'complete' && (
                          <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:C.emerald, backgroundColor:'rgba(16,185,129,0.12)', padding:'1px 5px', borderRadius:3, flexShrink:0 }}>NEW</span>
                        )}
                        {stage === 'processing' && (
                          <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:'rgba(20,184,166,0.6)', backgroundColor:'rgba(20,184,166,0.08)', padding:'1px 5px', borderRadius:3, flexShrink:0 }}>AI</span>
                        )}
                      </div>

                      {stage === 'processing' && (
                        <div>
                          <div style={{ fontFamily:"'Inter',sans-serif", fontSize:9, color:'rgba(100,116,139,0.65)', lineHeight:1.55, marginBottom:5 }}>
                            {job.status?.message ?? 'AI is chunking and parsing text in the background…'}
                          </div>
                          <div style={{ display:'flex', alignItems:'center', gap:6 }}>
                            <div style={{ flex:1, height:3, borderRadius:2, backgroundColor:'rgba(17,24,39,0.9)', overflow:'hidden' }}>
                              <div style={{ height:'100%', width:`${pagesTotal ? (pagesParsed/pagesTotal)*100 : (job.status?.progress ?? 0)}%`, borderRadius:2, background:`linear-gradient(90deg, ${C.teal}, ${C.tealDim})`, transition:'width 0.1s linear', boxShadow:'0 0 6px rgba(20,184,166,0.4)' }}/>
                            </div>
                            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.teal, flexShrink:0 }}>
                              {pagesTotal ? `${Math.round(pagesParsed)}/${pagesTotal}` : `${Math.round(job.status?.progress ?? 0)}%`}
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Other folders dimmed */}
              {folderCounts.filter(f => f.id !== activeFolder?.id).map(folder => (
                <div key={folder.id} style={{ display:'flex', alignItems:'center', gap:7, padding:'6px 12px', opacity:0.3 }}>
                  <svg width="13" height="11" viewBox="0 0 13 11" fill="none">
                    <path d="M1 2.5h11v7H1V2.5zm0 0V1.5h3.5l1 1H1z" fill="rgba(51,65,85,0.15)" stroke="rgba(51,65,85,0.5)" strokeWidth="0.8" strokeLinejoin="round"/>
                  </svg>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, fontWeight:600, color:'#334155', flex:1 }}>{folder.label}</span>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#334155' }}>{folder.notes.length}</span>
                </div>
              ))}
            </div>
          </div>

          {/* ── Right panel ── */}
          <div style={{ flex:1, display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', padding:40, gap:28 }}>

            {/* PROCESSING STATE */}
            {stage === 'processing' && (
              <>
                {/* Orbital spinner */}
                <div style={{ display:'flex', flexDirection:'column', alignItems:'center', gap:16 }}>
                  <div style={{ position:'relative', width:80, height:80 }}>
                    <svg width="80" height="80" viewBox="0 0 80 80" fill="none" style={{ position:'absolute', inset:0, animation:'spin 2s linear infinite' }}>
                      <circle cx="40" cy="40" r="36" stroke="rgba(20,184,166,0.12)" strokeWidth="3"/>
                      <path d="M40 4 A36 36 0 0 1 76 40" stroke={C.teal} strokeWidth="3" strokeLinecap="round"/>
                    </svg>
                    <svg width="80" height="80" viewBox="0 0 80 80" fill="none" style={{ position:'absolute', inset:0, animation:'spin 1.3s linear infinite reverse' }}>
                      <circle cx="40" cy="40" r="26" stroke="rgba(99,102,241,0.15)" strokeWidth="2"/>
                      <path d="M40 14 A26 26 0 0 1 66 40" stroke={C.indigo} strokeWidth="2" strokeLinecap="round"/>
                    </svg>
                    <div style={{ position:'absolute', inset:0, display:'flex', alignItems:'center', justifyContent:'center' }}>
                      <div style={{ width:26, height:26, borderRadius:'50%', background:'linear-gradient(135deg,#14b8a6,#6366f1)', display:'flex', alignItems:'center', justifyContent:'center' }}>
                        <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><circle cx="6" cy="6" r="2.2" fill="white"/></svg>
                      </div>
                    </div>
                  </div>
                  <div style={{ textAlign:'center' }}>
                    <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:18, fontWeight:800, color:C.text, letterSpacing:'-0.015em', marginBottom:5 }}>AI Processing in Background</div>
                    <div style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:C.muted }}>You can keep working — we'll notify you when done</div>
                  </div>
                </div>

                {/* Steps */}
                <div style={{ width:'100%', maxWidth:420, display:'flex', flexDirection:'column', gap:8 }}>
                  {[
                    { label:'Upload complete', done:true, active:false, color:C.emerald },
                    { label:'Chunking document into segments', done:(job.status?.progress ?? 0) > 25, active:(job.status?.progress ?? 0) <= 25, color:C.teal },
                    {
                      label: pagesTotal ? `Parsing text — ${Math.round(pagesParsed)} / ${pagesTotal} pages` : 'Parsing text',
                      done: pagesTotal > 0 && pagesParsed >= pagesTotal,
                      active: (job.status?.progress ?? 0) > 25,
                      color: C.teal,
                    },
                    { label:'Generating semantic embeddings', done:false, active:false, pending:true, color:C.indigo },
                    { label:'Linking to existing notes', done:false, active:false, pending:true, color:C.amber },
                  ].map((s, i) => (
                    <div key={i} style={{ display:'flex', alignItems:'center', gap:10, padding:'10px 14px', borderRadius:9, backgroundColor:'rgba(13,22,41,0.8)', border:`1px solid ${s.done ? s.color+'28' : s.active ? s.color+'22' : 'rgba(30,41,59,0.6)'}`, transition:'border-color 0.4s' }}>
                      <div style={{ width:20, height:20, borderRadius:'50%', flexShrink:0, display:'flex', alignItems:'center', justifyContent:'center', backgroundColor: s.done ? s.color+'18' : 'rgba(17,24,39,0.8)', border:`1.5px solid ${s.done ? s.color : s.active ? s.color : 'rgba(51,65,85,0.4)'}`, transition:'all 0.4s' }}>
                        {s.done ? (
                          <svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M2 5l2.5 2.5 4-4" stroke={s.color} strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/></svg>
                        ) : s.active ? (
                          <Spinner size={12} color={s.color} thickness={1.5}/>
                        ) : (
                          <div style={{ width:5, height:5, borderRadius:'50%', backgroundColor:'rgba(51,65,85,0.45)' }}/>
                        )}
                      </div>
                      <span style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color: s.done ? C.subtle : s.active ? C.text : 'rgba(71,85,105,0.65)', fontWeight: s.active ? 500 : 400, flex:1, transition:'color 0.3s' }}>{s.label}</span>
                      {(s as { pending?: boolean }).pending && <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'rgba(51,65,85,0.55)' }}>queued</span>}
                    </div>
                  ))}
                </div>
              </>
            )}

            {/* COMPLETE STATE */}
            {stage === 'complete' && (
              <div style={{ display:'flex', flexDirection:'column', alignItems:'center', gap:22, width:'100%', maxWidth:500, animation:'slideUp 0.4s ease' }}>
                <div style={{ textAlign:'center' }}>
                  <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:20, fontWeight:800, color:C.text, letterSpacing:'-0.015em', marginBottom:6 }}>
                    {summary.notes} Note{summary.notes !== 1 ? 's' : ''} Added to Your Library
                  </div>
                  <div style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:C.muted }}>
                    {summary.pages > 0 ? `${summary.pages} pages processed · ` : ''}
                    {summary.connections} new connection{summary.connections !== 1 ? 's' : ''} discovered
                  </div>
                </div>

                {/* Mini graph */}
                {preview && (
                  <div style={{ width:'100%', padding:'18px 20px', borderRadius:16, backgroundColor:'rgba(9,14,28,0.88)', border:'1px solid rgba(51,65,85,0.4)' }}>
                    <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted, letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:12 }}>Knowledge Graph — New Connections</div>
                    <svg width="100%" viewBox="0 0 470 350" fill="none" style={{ overflow:'visible' }}>
                      <defs>
                        <filter id="glow-new" x="-80%" y="-80%" width="260%" height="260%">
                          <feGaussianBlur in="SourceGraphic" stdDeviation="6" result="b"/>
                          <feColorMatrix in="b" type="matrix" values="0 0 0 0 0.97 0 0 0 0 0.62 0 0 0 0 0 0 0 0 0.9 0" result="c"/>
                          <feMerge><feMergeNode in="c"/><feMergeNode in="SourceGraphic"/></feMerge>
                        </filter>
                        <marker id="ga-bi" markerWidth="6" markerHeight="6" refX="1" refY="3" orient="auto-start-reverse">
                          <path d="M0,0.5 L0,5.5 L5,3 z" fill={BI_COLOR} opacity="0.9"/>
                        </marker>
                        <marker id="ga-bie" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                          <path d="M0,0.5 L0,5.5 L5,3 z" fill={BI_COLOR} opacity="0.9"/>
                        </marker>
                        <marker id="ga-uni" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                          <path d="M0,0.5 L0,5.5 L5,3 z" fill={UNI_COLOR} opacity="0.9"/>
                        </marker>
                      </defs>

                      {/* Edges — the new ones animate in */}
                      {preview.edges.map((edge, i) => {
                        if (edge.isNew && !graphAnimated) return null;
                        const bi = edge.type === 'bidirectional';
                        return (
                          <line key={`e-${i}`} x1={edge.a.x} y1={edge.a.y} x2={edge.b.x} y2={edge.b.y}
                            stroke={bi ? BI_COLOR : UNI_COLOR}
                            strokeWidth={edge.isNew ? (bi ? 2 : 1.4) : (bi ? 1.4 : 1)}
                            strokeDasharray={bi ? undefined : '4 3'}
                            strokeOpacity={edge.isNew ? 0.75 : 0.3}
                            markerEnd={bi ? 'url(#ga-bie)' : 'url(#ga-uni)'}
                            markerStart={bi ? 'url(#ga-bi)' : undefined}
                            style={edge.isNew ? { animation:`slideUp 0.35s ease ${i*0.08}s both` } : undefined}
                          />
                        );
                      })}

                      {/* Existing nodes */}
                      {preview.nodes.filter(n => !n.isNew).map(n => (
                        <g key={n.id}>
                          <circle cx={n.x} cy={n.y} r={n.r} fill={n.color} fillOpacity="0.72" stroke={n.color} strokeWidth="0.7" strokeOpacity="0.5"/>
                          <circle cx={n.x} cy={n.y} r={n.r*0.35} fill="white" opacity="0.5"/>
                          <text x={n.x} y={n.y + n.r + 11} textAnchor="middle" dominantBaseline="middle" style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, fill:'rgba(148,163,184,0.8)', pointerEvents:'none' }}>{n.label}</text>
                        </g>
                      ))}

                      {/* New nodes */}
                      {graphAnimated && preview.nodes.filter(n => n.isNew).map((n, i) => (
                        <g key={n.id} style={{ animation:`nodeAppear 0.65s cubic-bezier(.34,1.56,.64,1) ${i*0.06}s both` }}>
                          <circle cx={n.x} cy={n.y} r={n.r+14} fill={n.color} opacity="0.1" filter="url(#glow-new)"/>
                          <circle cx={n.x} cy={n.y} r={n.r} fill={n.color} stroke="white" strokeWidth="1.8" filter="url(#glow-new)"/>
                          <circle cx={n.x} cy={n.y} r={n.r*0.35} fill="white" opacity="0.88"/>
                          <text x={n.x} y={n.y + n.r + 12} textAnchor="middle" dominantBaseline="middle" style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8.5, fill:'white', fontWeight:'600', pointerEvents:'none' }}>{n.label}</text>
                          <rect x={n.x+n.r-1} y={n.y-n.r-11} width={26} height={12} rx={6} fill={C.emerald}/>
                          <text x={n.x+n.r+12} y={n.y-n.r-5} textAnchor="middle" dominantBaseline="middle" style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:7, fill:'white', fontWeight:'700' }}>NEW</text>
                        </g>
                      ))}
                    </svg>

                    <div style={{ display:'flex', gap:14, marginTop:6 }}>
                      <div style={{ display:'flex', alignItems:'center', gap:5 }}>
                        <svg width="20" height="5" viewBox="0 0 20 5"><line x1="1" y1="2.5" x2="19" y2="2.5" stroke={BI_COLOR} strokeWidth="2"/></svg>
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:9, color:C.muted }}>Bidirectional</span>
                      </div>
                      <div style={{ display:'flex', alignItems:'center', gap:5 }}>
                        <svg width="20" height="5" viewBox="0 0 20 5"><line x1="1" y1="2.5" x2="19" y2="2.5" stroke={UNI_COLOR} strokeWidth="1.5" strokeDasharray="4 3"/></svg>
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:9, color:C.muted }}>Unidirectional</span>
                      </div>
                      <div style={{ display:'flex', alignItems:'center', gap:5 }}>
                        <div style={{ width:8, height:8, borderRadius:'50%', backgroundColor:C.emerald }}/>
                        <span style={{ fontFamily:"'Inter',sans-serif", fontSize:9, color:C.muted }}>New note</span>
                      </div>
                    </div>
                  </div>
                )}

                <button onClick={reset}
                  style={{ padding:'9px 22px', borderRadius:8, fontSize:12, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor:'pointer', backgroundColor:'rgba(20,184,166,0.1)', color:C.tealDim, border:'1px solid rgba(20,184,166,0.3)', transition:'all 0.15s' }}
                  onMouseEnter={e => (e.currentTarget.style.backgroundColor='rgba(20,184,166,0.18)')}
                  onMouseLeave={e => (e.currentTarget.style.backgroundColor='rgba(20,184,166,0.1)')}
                >Upload Another File</button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ══ SPLITTING ════════════════════════════════════════════════════ */}
      {stage === 'splitting' && (
        <div style={{ flex:1, display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', gap:32, padding:40 }}>
          <div style={{ textAlign:'center' }}>
            <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:22, fontWeight:800, color:C.text, letterSpacing:'-0.02em', marginBottom:8 }}>
              AI Atomic Splitting
            </div>
            <div style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:C.muted }}>
              Analyzing your document and extracting independent knowledge concepts…
            </div>
          </div>

          {/* Splitting visualization */}
          <div style={{ width:'100%', maxWidth:520, display:'flex', flexDirection:'column', gap:12 }}>
            {/* Prompt chip */}
            <div style={{ display:'flex', alignItems:'center', gap:10, padding:'10px 14px', borderRadius:10, backgroundColor:'rgba(99,102,241,0.08)', border:'1px solid rgba(99,102,241,0.25)' }}>
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style={{ flexShrink:0 }}>
                <rect x="1" y="1" width="12" height="12" rx="2.5" stroke={C.indigo} strokeWidth="1.2"/>
                <path d="M4 4.5h6M4 7h4" stroke={C.indigo} strokeWidth="1" strokeLinecap="round"/>
              </svg>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.indigoDim, flex:1 }}>Zettelkasten Atomic Splitting Prompt</span>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'rgba(99,102,241,0.6)', backgroundColor:'rgba(99,102,241,0.12)', padding:'2px 7px', borderRadius:4 }}>active</span>
            </div>

            {/* Progress */}
            <div style={{ padding:'14px 16px', borderRadius:12, backgroundColor:'rgba(13,22,41,0.9)', border:`1px solid rgba(51,65,85,0.4)` }}>
              <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:10 }}>
                <div style={{ display:'flex', alignItems:'center', gap:7 }}>
                  <Spinner size={13} color={C.teal} thickness={1.5}/>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle }}>
                    Identifying atomic concepts
                  </span>
                </div>
                <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:13, fontWeight:700, color:C.teal }}>{Math.round(splitPct)}%</span>
              </div>
              <div style={{ height:6, borderRadius:6, backgroundColor:'rgba(17,24,39,0.9)', overflow:'hidden' }}>
                <div style={{ height:'100%', borderRadius:6, width:`${splitPct}%`, background:`linear-gradient(90deg, ${C.indigo}, ${C.teal})`, transition:'width 0.08s linear', boxShadow:`0 0 10px rgba(20,184,166,0.4)` }}/>
              </div>
              <div style={{ marginTop:10, fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted }}>
                {job.status?.message ?? 'Working…'}
              </div>
            </div>

            {/* Principle pills */}
            <div style={{ display:'flex', gap:6, flexWrap:'wrap' }}>
              {['Atomicity', 'Autonomy', 'Completeness'].map((p, i) => (
                <div key={p} style={{ display:'flex', alignItems:'center', gap:5, padding:'4px 10px', borderRadius:20, backgroundColor: splitPct > i * 30 ? `rgba(16,185,129,0.1)` : 'rgba(30,41,59,0.6)', border:`1px solid ${splitPct > i * 30 ? 'rgba(16,185,129,0.3)' : 'rgba(51,65,85,0.3)'}`, transition:'all 0.4s' }}>
                  <div style={{ width:5, height:5, borderRadius:'50%', backgroundColor: splitPct > i * 30 ? C.emerald : 'rgba(51,65,85,0.5)', transition:'background-color 0.4s' }}/>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color: splitPct > i * 30 ? C.emerald : C.muted, transition:'color 0.4s' }}>{p}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ══ REVIEW ═══════════════════════════════════════════════════════ */}
      {stage === 'review' && (
        <div style={{ flex:1, display:'flex', flexDirection:'column', overflow:'hidden' }}>

          {/* Header bar */}
          <div style={{ flexShrink:0, display:'flex', alignItems:'center', gap:12, padding:'12px 20px', borderBottom:'1px solid rgba(51,65,85,0.45)', backgroundColor:'rgba(10,16,32,0.6)' }}>
            <div style={{ flex:1 }}>
              <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:800, color:C.text, letterSpacing:'-0.015em' }}>
                Review Atomic Notes
              </div>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:C.muted, marginTop:2 }}>
                {reviewNotes.filter(n => n.status === 'approved').length} approved · {reviewNotes.filter(n => n.status === 'rejected').length} rejected · {reviewNotes.filter(n => n.status === 'pending').length} pending
              </div>
            </div>
            <button
              onClick={() => setReviewNotes(ns => ns.map(n => n.status === 'pending' ? { ...n, status: 'rejected' } : n))}
              style={{ padding:'6px 12px', borderRadius:7, fontSize:11, fontFamily:"'Inter',sans-serif", fontWeight:500, cursor:'pointer', backgroundColor:'rgba(244,63,94,0.08)', color:'#fb7185', border:'1px solid rgba(244,63,94,0.25)', transition:'all 0.15s' }}
              onMouseEnter={e => (e.currentTarget.style.backgroundColor = 'rgba(244,63,94,0.15)')}
              onMouseLeave={e => (e.currentTarget.style.backgroundColor = 'rgba(244,63,94,0.08)')}
            >Reject remaining</button>
            <button
              onClick={() => setReviewNotes(ns => ns.map(n => n.status === 'pending' ? { ...n, status: 'approved' } : n))}
              style={{ padding:'6px 12px', borderRadius:7, fontSize:11, fontFamily:"'Inter',sans-serif", fontWeight:500, cursor:'pointer', backgroundColor:'rgba(16,185,129,0.08)', color:C.emerald, border:'1px solid rgba(16,185,129,0.25)', transition:'all 0.15s' }}
              onMouseEnter={e => (e.currentTarget.style.backgroundColor = 'rgba(16,185,129,0.15)')}
              onMouseLeave={e => (e.currentTarget.style.backgroundColor = 'rgba(16,185,129,0.08)')}
            >Approve remaining</button>
            <button
              disabled={job.phase === 'committing'}
              onClick={() => void commitReview()}
              style={{ padding:'6px 16px', borderRadius:7, fontSize:11, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor: job.phase === 'committing' ? 'default' : 'pointer', background:`linear-gradient(135deg, ${C.teal}, ${C.indigo})`, color:'white', border:'none', boxShadow:'0 2px 12px rgba(20,184,166,0.3)', opacity: job.phase === 'committing' ? 0.6 : 1, transition:'opacity 0.15s' }}
            >
              {job.phase === 'committing'
                ? 'Saving…'
                : `Add ${reviewNotes.filter(n => n.status !== 'rejected').length} to Library →`}
            </button>
          </div>

          {/* Cards grid */}
          <div style={{ flex:1, overflowY:'auto', padding:'16px 20px', display:'flex', flexDirection:'column', gap:10 }}>
            {reviewNotes.map((note, idx) => {
              const isExpanded = expandedCard === note.id;
              const isEditing = editingCard === note.id;
              const statusColor = note.status === 'approved' ? C.emerald : note.status === 'rejected' ? C.rose : C.muted;
              const tagColor =
                (note.category && view.colors[note.category]) ??
                categories.find(t => note.tags[0]?.toLowerCase().includes(t.id))?.color ??
                C.indigo;

              return (
                <div key={note.id} style={{
                  borderRadius:12,
                  backgroundColor: note.status === 'rejected' ? 'rgba(10,16,32,0.3)' : 'rgba(13,22,41,0.85)',
                  border:`1px solid ${note.status === 'approved' ? 'rgba(16,185,129,0.35)' : note.status === 'rejected' ? 'rgba(244,63,94,0.15)' : 'rgba(51,65,85,0.45)'}`,
                  opacity: note.status === 'rejected' ? 0.5 : 1,
                  transition:'all 0.2s',
                }}>
                  {/* Card header */}
                  <div style={{ display:'flex', alignItems:'flex-start', gap:10, padding:'12px 14px' }}>
                    <div style={{ width:22, height:22, borderRadius:6, backgroundColor: note.status === 'approved' ? 'rgba(16,185,129,0.15)' : note.status === 'rejected' ? 'rgba(244,63,94,0.1)' : 'rgba(51,65,85,0.25)', display:'flex', alignItems:'center', justifyContent:'center', flexShrink:0, marginTop:1 }}>
                      <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, fontWeight:700, color: statusColor }}>{idx + 1}</span>
                    </div>

                    {/* Title + summary */}
                    <div style={{ flex:1, minWidth:0 }}>
                      {isEditing ? (
                        <input
                          autoFocus
                          value={editTitle}
                          onChange={e => setEditTitle(e.target.value)}
                          onBlur={() => {
                            setReviewNotes(ns => ns.map(n => n.id === note.id ? { ...n, title: editTitle || n.title } : n));
                            setEditingCard(null);
                          }}
                          onKeyDown={e => { if (e.key === 'Enter') { setReviewNotes(ns => ns.map(n => n.id === note.id ? { ...n, title: editTitle || n.title } : n)); setEditingCard(null); } if (e.key === 'Escape') setEditingCard(null); }}
                          style={{ width:'100%', fontFamily:"'Inter',sans-serif", fontSize:13, fontWeight:600, color:C.text, background:'rgba(30,41,59,0.8)', border:`1px solid ${C.teal}`, borderRadius:6, padding:'3px 8px', outline:'none', marginBottom:4 }}
                        />
                      ) : (
                        <div style={{ display:'flex', alignItems:'center', gap:6, marginBottom:3 }}>
                          <span style={{ fontFamily:"'Inter',sans-serif", fontSize:13, fontWeight:600, color: note.status === 'rejected' ? C.muted : C.text, lineHeight:1.3 }}>{note.title}</span>
                          <button onClick={() => { setEditingCard(note.id); setEditTitle(note.title); }}
                            style={{ background:'none', border:'none', cursor:'pointer', color:'rgba(51,65,85,0.6)', padding:0, flexShrink:0, display:'flex', alignItems:'center', transition:'color 0.15s' }}
                            onMouseEnter={e => (e.currentTarget.style.color = C.muted)}
                            onMouseLeave={e => (e.currentTarget.style.color = 'rgba(51,65,85,0.6)')}
                          >
                            <svg width="11" height="11" viewBox="0 0 11 11" fill="none">
                              <path d="M7.5 1.5l2 2L3 10H1v-2L7.5 1.5z" stroke="currentColor" strokeWidth="1.1" strokeLinecap="round" strokeLinejoin="round"/>
                            </svg>
                          </button>
                        </div>
                      )}
                      <p style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:C.muted, margin:0, lineHeight:1.55 }}>{note.summary}</p>
                    </div>

                    {/* Tags */}
                    <div style={{ display:'flex', gap:4, flexWrap:'wrap', flexShrink:0, maxWidth:160, justifyContent:'flex-end' }}>
                      {note.tags.map(tag => (
                        <span key={tag} style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, padding:'2px 6px', borderRadius:4, backgroundColor: tagColor + '18', color: tagColor, border:`1px solid ${tagColor}28` }}>{tag}</span>
                      ))}
                    </div>

                    {/* Actions */}
                    <div style={{ display:'flex', gap:4, flexShrink:0 }}>
                      <button
                        onClick={() => setExpandedCard(isExpanded ? null : note.id)}
                        style={{ width:26, height:26, borderRadius:6, display:'flex', alignItems:'center', justifyContent:'center', background:'none', border:'1px solid rgba(51,65,85,0.3)', cursor:'pointer', color:C.muted, transition:'all 0.15s' }}
                        onMouseEnter={e => { e.currentTarget.style.borderColor = 'rgba(51,65,85,0.6)'; e.currentTarget.style.color = C.subtle; }}
                        onMouseLeave={e => { e.currentTarget.style.borderColor = 'rgba(51,65,85,0.3)'; e.currentTarget.style.color = C.muted; }}
                        title={isExpanded ? 'Collapse' : 'Expand content'}
                      >
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" style={{ transition:'transform 0.2s', transform: isExpanded ? 'rotate(180deg)' : 'none' }}>
                          <path d="M2 3.5l3 3 3-3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round"/>
                        </svg>
                      </button>
                      <button
                        onClick={() => setReviewNotes(ns => ns.map(n => n.id === note.id ? { ...n, status: note.status === 'rejected' ? 'pending' : 'rejected' } : n))}
                        style={{ width:26, height:26, borderRadius:6, display:'flex', alignItems:'center', justifyContent:'center', background: note.status === 'rejected' ? 'rgba(244,63,94,0.12)' : 'none', border:`1px solid ${note.status === 'rejected' ? 'rgba(244,63,94,0.4)' : 'rgba(51,65,85,0.3)'}`, cursor:'pointer', color: note.status === 'rejected' ? '#fb7185' : C.muted, transition:'all 0.15s' }}
                        onMouseEnter={e => { if (note.status !== 'rejected') { e.currentTarget.style.borderColor = 'rgba(244,63,94,0.4)'; e.currentTarget.style.color = '#fb7185'; } }}
                        onMouseLeave={e => { if (note.status !== 'rejected') { e.currentTarget.style.borderColor = 'rgba(51,65,85,0.3)'; e.currentTarget.style.color = C.muted; } }}
                        title={note.status === 'rejected' ? 'Restore' : 'Reject'}
                      >
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                          <path d="M2 2l6 6M8 2L2 8" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/>
                        </svg>
                      </button>
                      <button
                        onClick={() => setReviewNotes(ns => ns.map(n => n.id === note.id ? { ...n, status: note.status === 'approved' ? 'pending' : 'approved' } : n))}
                        style={{ width:26, height:26, borderRadius:6, display:'flex', alignItems:'center', justifyContent:'center', background: note.status === 'approved' ? 'rgba(16,185,129,0.12)' : 'none', border:`1px solid ${note.status === 'approved' ? 'rgba(16,185,129,0.4)' : 'rgba(51,65,85,0.3)'}`, cursor:'pointer', color: note.status === 'approved' ? C.emerald : C.muted, transition:'all 0.15s' }}
                        onMouseEnter={e => { if (note.status !== 'approved') { e.currentTarget.style.borderColor = 'rgba(16,185,129,0.4)'; e.currentTarget.style.color = C.emerald; } }}
                        onMouseLeave={e => { if (note.status !== 'approved') { e.currentTarget.style.borderColor = 'rgba(51,65,85,0.3)'; e.currentTarget.style.color = C.muted; } }}
                        title={note.status === 'approved' ? 'Unapprove' : 'Approve'}
                      >
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                          <path d="M1.5 5l2.5 2.5 5-5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/>
                        </svg>
                      </button>
                    </div>
                  </div>

                  {/* Expanded content */}
                  {isExpanded && (
                    <div style={{ borderTop:'1px solid rgba(51,65,85,0.3)', padding:'12px 14px 14px' }}>
                      <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, fontWeight:600, color:C.muted, letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:8 }}>Full Note Content</div>
                      <div style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:C.subtle, lineHeight:1.7, whiteSpace:'pre-wrap' }}>{note.content}</div>
                    </div>
                  )}
                </div>
              );
            })}

            {reviewNotes.length === 0 && (
              <div style={{ padding:'40px 0', textAlign:'center', fontFamily:"'Inter',sans-serif", fontSize:12, color:C.muted }}>
                The back-end returned no atomic notes for this document.
              </div>
            )}
          </div>
        </div>
      )}

      {/* ══ ERROR ════════════════════════════════════════════════════════ */}
      {stage === 'error' && (
        <div style={{ flex:1, display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', gap:16, padding:40, textAlign:'center' }}>
          <div style={{ width:52, height:52, borderRadius:14, backgroundColor:'rgba(244,63,94,0.1)', border:'1px solid rgba(244,63,94,0.3)', display:'flex', alignItems:'center', justifyContent:'center' }}>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
              <path d="M12 7v6M12 16.5v.5" stroke="#fb7185" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="12" cy="12" r="9" stroke="#fb7185" strokeWidth="1.5"/>
            </svg>
          </div>
          <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:18, fontWeight:800, color:C.text }}>
            Upload failed
          </div>
          <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:11, color:C.muted, maxWidth:520, lineHeight:1.7 }}>
            {job.error}
          </div>
          <div style={{ display:'flex', gap:8, marginTop:4 }}>
            <button onClick={startUpload} style={{ padding:'8px 18px', borderRadius:8, fontSize:12, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor:'pointer', backgroundColor:'rgba(20,184,166,0.1)', color:C.tealDim, border:'1px solid rgba(20,184,166,0.3)' }}>
              Retry upload
            </button>
            <button onClick={reset} style={{ padding:'8px 18px', borderRadius:8, fontSize:12, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor:'pointer', backgroundColor:'transparent', color:C.muted, border:`1px solid ${C.border}` }}>
              Start over
            </button>
          </div>
        </div>
      )}

      {/* ══ TOAST ═════════════════════════════════════════════════════════ */}
      {showToast && !toastDismissed && (
        <div style={{
          position:'absolute', bottom:24, right:24, width:352,
          padding:'14px 16px', borderRadius:14,
          backgroundColor:'rgba(9,14,28,0.97)',
          border:`1px solid ${C.emerald}38`,
          boxShadow:`0 0 0 1px ${C.emerald}14, 0 8px 40px rgba(0,0,0,0.65), 0 0 30px rgba(16,185,129,0.12)`,
          backdropFilter:'blur(20px)',
          animation:'slideUp 0.4s cubic-bezier(.34,1.56,.64,1)',
          zIndex:50,
          display:'flex', alignItems:'flex-start', gap:12,
        }}>
          <div style={{ width:38, height:38, borderRadius:10, backgroundColor:'rgba(16,185,129,0.12)', border:`1px solid ${C.emerald}30`, display:'flex', alignItems:'center', justifyContent:'center', flexShrink:0 }}>
            <span style={{ fontSize:18 }}>🎉</span>
          </div>
          <div style={{ flex:1 }}>
            <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:13, fontWeight:700, color:C.text, marginBottom:4 }}>
              Knowledge Extraction Complete!
            </div>
            <div style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color:C.muted, lineHeight:1.6 }}>
              <strong style={{ color:C.emerald }}>{summary.notes} note{summary.notes !== 1 ? 's' : ''}</strong> added.{' '}
              <strong style={{ color:BI_COLOR }}>{summary.connections} connection{summary.connections !== 1 ? 's' : ''}</strong> generated.
            </div>
            {/* Auto-dismiss bar */}
            <div style={{ marginTop:8, height:2, borderRadius:1, backgroundColor:'rgba(30,41,59,0.8)', overflow:'hidden' }}>
              <div style={{ height:'100%', width:'100%', borderRadius:1, backgroundColor:C.emerald, transformOrigin:'left', animation:'shimmer 7s linear forwards' }}/>
            </div>
          </div>
          <button onClick={() => setToastDismissed(true)}
            style={{ background:'none', border:'none', cursor:'pointer', color:C.muted, fontSize:16, lineHeight:1, padding:2, flexShrink:0, transition:'color 0.15s' }}
            onMouseEnter={e => (e.currentTarget.style.color = C.subtle)}
            onMouseLeave={e => (e.currentTarget.style.color = C.muted)}
          >×</button>
        </div>
      )}
    </div>
  );
}

const labelSt: React.CSSProperties = {
  display:'block', marginBottom:7,
  fontFamily:"'JetBrains Mono',monospace", fontSize:9, fontWeight:600,
  color:'#475569', letterSpacing:'0.1em', textTransform:'uppercase',
};
