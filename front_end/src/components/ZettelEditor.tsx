import { useState, useRef, useEffect } from 'react';

/* ─── Color palette ─────────────────────────────────────────────────────── */
const C = {
  bg:       '#090e1c',
  sidebar:  '#0a1020',
  panel:    '#0d1629',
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

/* ─── Data model ────────────────────────────────────────────────────────── */
interface Note { id: string; title: string; tag: string; }
interface Relation {
  fromId: string;
  toId: string;
  type: 'bidirectional' | 'unidirectional';
  semanticLabel: string;
}

const TAG_CATEGORIES = [
  { id: 'neuroscience', label: 'Neuroscience',     color: C.teal,   icon: '🧠' },
  { id: 'learning',     label: 'Learning Methods',  color: C.indigo, icon: '📚' },
  { id: 'psychology',   label: 'Psychology',         color: C.amber,  icon: '🧩' },
  { id: 'health',       label: 'Health & Sleep',     color: C.rose,   icon: '💤' },
];

const NOTES: Note[] = [
  { id: 'fc',    title: 'The Forgetting Curve',    tag: 'neuroscience' },
  { id: 'mc',    title: 'Memory Consolidation',    tag: 'neuroscience' },
  { id: 'ltp',   title: 'Long-term Potentiation',  tag: 'neuroscience' },
  { id: 'hip',   title: 'Hippocampus Role',         tag: 'neuroscience' },
  { id: 'sp',    title: 'Synaptic Plasticity',      tag: 'neuroscience' },
  { id: 'wm',    title: 'Working Memory',           tag: 'neuroscience' },
  { id: 'ar',    title: 'Active Recall',            tag: 'learning' },
  { id: 'sr',    title: 'Spaced Repetition',        tag: 'learning' },
  { id: 'rp',    title: 'Retrieval Practice',       tag: 'learning' },
  { id: 'inter', title: 'Interleaving',             tag: 'learning' },
  { id: 'dd',    title: 'Desirable Difficulties',   tag: 'learning' },
  { id: 'cl',    title: 'Cognitive Load',           tag: 'psychology' },
  { id: 'meta',  title: 'Metacognition',            tag: 'psychology' },
  { id: 'fs',    title: 'Flow State',               tag: 'psychology' },
  { id: 'attn',  title: 'Attention Span',           tag: 'psychology' },
  { id: 'sd',    title: 'Sleep Deprivation',        tag: 'health' },
  { id: 'rem',   title: 'REM Sleep',                tag: 'health' },
  { id: 'str',   title: 'Stress Responses',         tag: 'health' },
  { id: 'cort',  title: 'Cortisol Impact',          tag: 'health' },
];

const RELATIONS: Relation[] = [
  // Within Neuroscience
  { fromId: 'fc',  toId: 'mc',   type: 'unidirectional', semanticLabel: 'Causal Mechanism' },
  { fromId: 'fc',  toId: 'ltp',  type: 'unidirectional', semanticLabel: 'Neurological Substrate' },
  { fromId: 'ltp', toId: 'hip',  type: 'bidirectional',  semanticLabel: 'Mutual Dependency' },
  // Within Learning
  { fromId: 'ar',   toId: 'sr',   type: 'bidirectional',  semanticLabel: 'Mutual Causality' },
  { fromId: 'ar',   toId: 'rp',   type: 'unidirectional', semanticLabel: 'Prerequisite for' },
  { fromId: 'inter',toId: 'dd',   type: 'unidirectional', semanticLabel: 'Supports' },
  // Within Psychology
  { fromId: 'cl',  toId: 'meta', type: 'bidirectional',  semanticLabel: 'Bidirectional Influence' },
  { fromId: 'fs',  toId: 'attn', type: 'unidirectional', semanticLabel: 'Prerequisite for' },
  // Within Health
  { fromId: 'sd',  toId: 'rem',  type: 'unidirectional', semanticLabel: 'Inhibits' },
  { fromId: 'str', toId: 'cort', type: 'bidirectional',  semanticLabel: 'Mutual Influence' },
  // Cross-tag
  { fromId: 'fc',  toId: 'ar',   type: 'bidirectional',  semanticLabel: 'Mutual Causality' },
  { fromId: 'sd',  toId: 'mc',   type: 'unidirectional', semanticLabel: 'Inhibits' },
  { fromId: 'str', toId: 'wm',   type: 'unidirectional', semanticLabel: 'Inhibits' },
  { fromId: 'ltp', toId: 'ar',   type: 'unidirectional', semanticLabel: 'Enables' },
];

const noteMap = Object.fromEntries(NOTES.map(n => [n.id, n]));

/* Compute which notes are unidirectional children within a tag */
function intraTagUniRelations(tag: string) {
  const tagIds = new Set(NOTES.filter(n => n.tag === tag).map(n => n.id));
  return RELATIONS.filter(r => r.type === 'unidirectional' && tagIds.has(r.fromId) && tagIds.has(r.toId));
}
function intraTagBiRelations(tag: string) {
  const tagIds = new Set(NOTES.filter(n => n.tag === tag).map(n => n.id));
  return RELATIONS.filter(r => r.type === 'bidirectional' && tagIds.has(r.fromId) && tagIds.has(r.toId));
}
function isIntraChild(noteId: string, tag: string) {
  return intraTagUniRelations(tag).some(r => r.toId === noteId);
}
function getIntraUniChildren(noteId: string, tag: string): Note[] {
  return intraTagUniRelations(tag)
    .filter(r => r.fromId === noteId)
    .map(r => noteMap[r.toId])
    .filter(Boolean);
}
function getBiPeers(noteId: string, tag: string): string[] {
  return intraTagBiRelations(tag)
    .filter(r => r.fromId === noteId || r.toId === noteId)
    .map(r => r.fromId === noteId ? r.toId : r.fromId);
}

/* ─── AI Recommendations ─────────────────────────────────────────────────── */
interface AIRec {
  fromId: string; toId: string;
  semanticType: string;
  linkType: 'bidirectional' | 'unidirectional';
  strength: number;
  description: string;
  color: string;
}

const AI_RECOMMENDATIONS: AIRec[] = [
  { fromId: 'fc',  toId: 'ar',  semanticType: 'Mutual Causality',    linkType: 'bidirectional',  strength: 92, color: C.teal,   description: 'Active retrieval counteracts decay by resetting memory stability via reconsolidation.' },
  { fromId: 'fc',  toId: 'mc',  semanticType: 'Causal Mechanism',    linkType: 'unidirectional', strength: 88, color: C.indigo, description: 'Memory consolidation is the biological process the forgetting curve models behaviorally.' },
  { fromId: 'fc',  toId: 'sr',  semanticType: 'Supporting Evidence', linkType: 'unidirectional', strength: 85, color: C.emerald,description: 'Spaced repetition schedules are derived from the exponential decay formula R = e^(−t/S).' },
  { fromId: 'sd',  toId: 'fc',  semanticType: 'Contradiction',       linkType: 'unidirectional', strength: 74, color: C.rose,   description: 'Sleep deprivation disrupts REM consolidation, accelerating decay beyond typical rates.' },
  { fromId: 'fc',  toId: 'ltp', semanticType: 'Neurological Basis',  linkType: 'unidirectional', strength: 81, color: C.amber,  description: 'LTP is the synaptic mechanism whose weakening produces the behavioral pattern Ebbinghaus observed.' },
];

/* ─── Chat ───────────────────────────────────────────────────────────────── */
interface ChatMsg { role: 'user' | 'ai'; text: string; }

const AI_REPLIES: Record<string, string> = {
  default: "Based on **The Forgetting Curve**, I can help you explore note connections, suggest relationship types, or generate a synthesis. What would you like to dig into?",
  link: "I'd recommend linking this note to **Active Recall** with a *Mutual Causality* bidirectional relationship — they share a reinforcing mechanism through spaced retrieval practice.",
  split: "This note is dense enough to split into 3 atomic notes: (1) Ebbinghaus's decay formula, (2) neurological encoding via LTP, and (3) countermeasures. Want me to draft them?",
  summary: "**Summary:** Ebbinghaus (1885) showed memory decays exponentially. The steepest drop is in the first 20 minutes. Active retrieval + spaced repetition counteract this by resetting consolidation.",
  tag: "Suggested categories: this note fits `Neuroscience` as a root concept. Its unidirectional children should be `Memory Consolidation` and `Long-term Potentiation`.",
};

function getAiReply(input: string): string {
  const q = input.toLowerCase();
  if (q.includes('link') || q.includes('connect') || q.includes('relat')) return AI_REPLIES.link;
  if (q.includes('split') || q.includes('atom') || q.includes('chunk')) return AI_REPLIES.split;
  if (q.includes('summar') || q.includes('tldr') || q.includes('short')) return AI_REPLIES.summary;
  if (q.includes('tag') || q.includes('label') || q.includes('categor')) return AI_REPLIES.tag;
  return AI_REPLIES.default;
}

/* ─── Component ─────────────────────────────────────────────────────────── */
export interface UploadedNote { id: string; title: string; tag: string; }

export default function ZettelEditor({ newNote }: { newNote?: UploadedNote }) {
  const [collapsed, setCollapsed] = useState(false);
  const [openCats, setOpenCats] = useState(new Set(['neuroscience']));
  const [expandedNotes, setExpandedNotes] = useState(new Set(['fc']));
  const [active, setActive] = useState('fc');
  const [librarySearch, setLibrarySearch] = useState('');
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [aiTyping, setAiTyping] = useState(false);
  const [newNoteDismissed, setNewNoteDismissed] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const prevNewNoteId = useRef<string | undefined>(undefined);

  // When a new note arrives, inject it, open its category, and auto-select it
  useEffect(() => {
    if (!newNote || newNote.id === prevNewNoteId.current) return;
    prevNewNoteId.current = newNote.id;
    setNewNoteDismissed(false);
    setOpenCats(s => { const n = new Set(s); n.add(newNote.tag); return n; });
    setActive(newNote.id);
  }, [newNote]);

  // Build the live notes list (base + injected new note)
  const allNotes: Note[] = newNote && !NOTES.some(n => n.id === newNote.id)
    ? [...NOTES, { id: newNote.id, title: newNote.title, tag: newNote.tag }]
    : NOTES;
  const allNoteMap = Object.fromEntries(allNotes.map(n => [n.id, n]));

  const sendMessage = () => {
    const text = chatInput.trim();
    if (!text) return;
    setMessages(prev => [...prev, { role: 'user', text }]);
    setChatInput('');
    setAiTyping(true);
    setTimeout(() => {
      setMessages(prev => [...prev, { role: 'ai', text: getAiReply(text) }]);
      setAiTyping(false);
      setTimeout(() => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 50);
    }, 800);
  };

  const toggleCat = (id: string) => setOpenCats(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const toggleNoteExpand = (id: string) => setExpandedNotes(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });

  /* Render a single note row with optional nesting */
  const renderNoteRow = (note: Note, depth: number, tagColor: string) => {
    const isActive = active === note.id;
    const children = getIntraUniChildren(note.id, note.tag);
    const biPeers = getBiPeers(note.id, note.tag);
    const isExpanded = expandedNotes.has(note.id);
    const hasChildren = children.length > 0;

    return (
      <div key={note.id}>
        <button
          onClick={() => { setActive(note.id); if (hasChildren) toggleNoteExpand(note.id); }}
          style={{
            width: '100%', display: 'flex', alignItems: 'center', gap: 5,
            paddingLeft: 12 + depth * 14, paddingRight: 8, paddingTop: 4, paddingBottom: 4,
            background: 'none', border: 'none', borderLeft: isActive ? `2px solid ${tagColor}` : '2px solid transparent',
            cursor: 'pointer', textAlign: 'left',
            backgroundColor: isActive ? `${tagColor}0e` : 'transparent',
            transition: 'all 0.12s',
          }}
          onMouseEnter={e => { if (!isActive) e.currentTarget.style.backgroundColor = 'rgba(51,65,85,0.15)'; }}
          onMouseLeave={e => { if (!isActive) e.currentTarget.style.backgroundColor = 'transparent'; }}
        >
          {/* Expand toggle for notes with uni-children */}
          {hasChildren ? (
            <svg width="8" height="8" viewBox="0 0 8 8" fill="none" style={{ flexShrink: 0, color: C.muted, transition: 'transform 0.2s', transform: isExpanded ? 'rotate(90deg)' : 'none' }}>
              <path d="M2 1l4 3-4 3V1z" fill="currentColor"/>
            </svg>
          ) : (
            <div style={{ width: 8, flexShrink: 0 }}/>
          )}

          {/* Note icon */}
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" style={{ flexShrink: 0, color: isActive ? tagColor : C.muted }}>
            <rect x="1" y="1" width="8" height="8" rx="1.2" stroke="currentColor" strokeWidth="0.9"/>
            <line x1="3" y1="3.8" x2="7" y2="3.8" stroke="currentColor" strokeWidth="0.7"/>
            <line x1="3" y1="5.5" x2="6" y2="5.5" stroke="currentColor" strokeWidth="0.7"/>
          </svg>

          <span style={{
            fontFamily: "'Inter',sans-serif", fontSize: 11,
            fontWeight: isActive ? 500 : 400,
            color: isActive ? tagColor : C.muted,
            flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
            transition: 'color 0.12s',
          }}>{note.title}</span>

          {/* NEW badge for freshly uploaded note */}
          {newNote && note.id === newNote.id && !newNoteDismissed && (
            <span
              onClick={e => { e.stopPropagation(); setNewNoteDismissed(true); }}
              style={{
                fontFamily: "'JetBrains Mono',monospace", fontSize: 8, fontWeight: 700,
                color: '#ffffff', backgroundColor: C.emerald,
                padding: '1px 5px', borderRadius: 3, flexShrink: 0,
                cursor: 'pointer', letterSpacing: '0.04em',
              }}
            >NEW</span>
          )}

          {/* Bidirectional peer indicator */}
          {biPeers.length > 0 && (
            <span style={{
              fontFamily: "'JetBrains Mono',monospace", fontSize: 8,
              color: tagColor, opacity: 0.7, flexShrink: 0,
              backgroundColor: `${tagColor}14`, padding: '1px 4px', borderRadius: 3,
            }}>↔{biPeers.length}</span>
          )}
        </button>

        {/* Unidirectional children (nested) */}
        {hasChildren && isExpanded && (
          <div style={{ borderLeft: `1px dashed rgba(51,65,85,0.4)`, marginLeft: 20 + depth * 14 }}>
            {children.map(child => renderNoteRow(child, depth + 1, tagColor))}
          </div>
        )}
      </div>
    );
  };

  const activeNote = allNoteMap[active];
  const activeCat = TAG_CATEGORIES.find(c => c.id === activeNote?.tag);

  return (
    <div style={{ display: 'flex', height: '100%', overflow: 'hidden', backgroundColor: C.bg }}>

      {/* ── Sidebar ── */}
      <aside style={{
        flexShrink: 0, display: 'flex', flexDirection: 'column',
        width: collapsed ? 46 : 240,
        transition: 'width 0.25s cubic-bezier(.4,0,.2,1)',
        borderRight: `1px solid ${C.border}`,
        backgroundColor: C.sidebar,
        overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 10px 10px 12px', borderBottom: `1px solid ${C.border}`, flexShrink: 0 }}>
          {!collapsed && <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, fontWeight: 600, color: C.muted, letterSpacing: '0.12em', textTransform: 'uppercase' }}>Library</span>}
          <button onClick={() => setCollapsed(!collapsed)}
            style={{ marginLeft: 'auto', width: 22, height: 22, borderRadius: 4, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'transparent', border: 'none', cursor: 'pointer', color: C.muted, transition: 'color 0.15s, background 0.15s' }}
            onMouseEnter={e => { e.currentTarget.style.color = C.subtle; e.currentTarget.style.background = 'rgba(51,65,85,0.3)'; }}
            onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.background = 'transparent'; }}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
              <path d={collapsed ? 'M3 1.5l4 3.5-4 3.5' : 'M7 1.5L3 5l4 3.5'} stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </button>
        </div>

        {!collapsed && (
          <div style={{ flex: 1, overflowY: 'auto', padding: '8px 0' }}>
            {/* Search */}
            <div style={{ padding: '0 10px 10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '5px 8px', borderRadius: 6, backgroundColor: 'rgba(30,41,59,0.7)', border: '1px solid rgba(51,65,85,0.45)' }}>
                <svg width="10" height="10" viewBox="0 0 10 10" fill="none" style={{ flexShrink: 0, color: C.muted }}>
                  <circle cx="4.2" cy="4.2" r="3" stroke="currentColor" strokeWidth="1.1"/>
                  <line x1="6.5" y1="6.5" x2="9" y2="9" stroke="currentColor" strokeWidth="1.1" strokeLinecap="round"/>
                </svg>
                <input type="text" placeholder="Search notes…" value={librarySearch}
                  onChange={e => setLibrarySearch(e.target.value)}
                  style={{ flex: 1, background: 'none', border: 'none', outline: 'none', fontFamily: "'Inter',sans-serif", fontSize: 11, color: C.subtle, caretColor: C.teal }}
                />
                {librarySearch && <button onClick={() => setLibrarySearch('')} style={{ background: 'none', border: 'none', cursor: 'pointer', color: C.muted, fontSize: 12, lineHeight: 1, padding: 0 }}>×</button>}
              </div>
            </div>

            {/* Tag categories → notes tree */}
            {TAG_CATEGORIES.map(cat => {
              const catNotes = allNotes.filter(n => n.tag === cat.id);
              const rootNotes = catNotes.filter(n => !isIntraChild(n.id, cat.id));
              const filtered = librarySearch
                ? catNotes.filter(n => n.title.toLowerCase().includes(librarySearch.toLowerCase()))
                : null;
              if (librarySearch && filtered!.length === 0) return null;
              const isOpen = openCats.has(cat.id) || !!librarySearch;

              return (
                <div key={cat.id}>
                  {/* Category header */}
                  <button
                    onClick={() => toggleCat(cat.id)}
                    style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 7, padding: '6px 10px 6px 12px', background: 'none', border: 'none', cursor: 'pointer', textAlign: 'left', transition: 'background 0.12s' }}
                    onMouseEnter={e => (e.currentTarget.style.background = 'rgba(51,65,85,0.15)')}
                    onMouseLeave={e => (e.currentTarget.style.background = 'none')}
                  >
                    {/* Folder icon */}
                    <svg width="13" height="11" viewBox="0 0 13 11" fill="none" style={{ flexShrink: 0 }}>
                      <path d={isOpen
                        ? 'M1 2.5h11l-.9 7H1.9L1 2.5zm0 0V1.5h3.5l1 1H1z'
                        : 'M1 2.5h11v7H1V2.5zm0 0V1.5h3.5l1 1H1z'}
                        fill={`${cat.color}22`} stroke={cat.color} strokeWidth="0.8" strokeLinejoin="round"/>
                    </svg>
                    <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 11, fontWeight: 600, color: C.subtle, flex: 1 }}>{cat.label}</span>
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: cat.color, backgroundColor: `${cat.color}14`, padding: '1px 5px', borderRadius: 3 }}>
                      {catNotes.length}
                    </span>
                    <svg width="8" height="8" viewBox="0 0 8 8" fill="none" style={{ flexShrink: 0, color: C.muted, transition: 'transform 0.2s', transform: isOpen ? 'rotate(90deg)' : 'none', marginLeft: 2 }}>
                      <path d="M2 1l4 3-4 3V1z" fill="currentColor"/>
                    </svg>
                  </button>

                  {/* Notes inside this category */}
                  {isOpen && (
                    <div style={{ borderLeft: `1px solid ${cat.color}22`, marginLeft: 14, marginBottom: 2 }}>
                      {(librarySearch ? filtered! : rootNotes).map(note =>
                        renderNoteRow(note, 0, cat.color)
                      )}
                    </div>
                  )}
                </div>
              );
            })}

            {/* Legend for link types */}
            <div style={{ margin: '12px 10px 4px', padding: '10px', borderRadius: 8, backgroundColor: 'rgba(17,24,39,0.7)', border: '1px solid rgba(51,65,85,0.3)' }}>
              <div style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 8, color: C.muted, letterSpacing: '0.1em', textTransform: 'uppercase', marginBottom: 7 }}>Link Types</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                  <svg width="28" height="8" viewBox="0 0 28 8" fill="none">
                    <line x1="2" y1="4" x2="26" y2="4" stroke={C.teal} strokeWidth="1.2"/>
                    <path d="M3 2l-2 2 2 2" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                    <path d="M25 2l2 2-2 2" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                  </svg>
                  <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, color: C.muted }}>Bidirectional — peer notes</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                  <svg width="28" height="8" viewBox="0 0 28 8" fill="none">
                    <line x1="2" y1="4" x2="22" y2="4" stroke={C.indigoDim} strokeWidth="1.2" strokeDasharray="3 2"/>
                    <path d="M21 2l4 2-4 2" fill={C.indigoDim}/>
                  </svg>
                  <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, color: C.muted }}>Unidirectional — parent → child</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {collapsed && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, paddingTop: 12 }}>
            {TAG_CATEGORIES.map(cat => (
              <button key={cat.id} title={cat.label}
                style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: 14, opacity: 0.5, transition: 'opacity 0.15s' }}
                onMouseEnter={e => (e.currentTarget.style.opacity = '1')}
                onMouseLeave={e => (e.currentTarget.style.opacity = '0.5')}
              >{cat.icon}</button>
            ))}
          </div>
        )}
      </aside>

      {/* ── Editor ── */}
      <main style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', backgroundColor: C.bg }}>
        {/* Toolbar */}
        <div style={{ flexShrink: 0, display: 'flex', alignItems: 'center', gap: 2, padding: '0 16px', height: 38, borderBottom: `1px solid ${C.border}`, backgroundColor: C.sidebar }}>
          {[['B'], ['I'], ['S']].map(([label]) => (
            <button key={label} style={{ width: 26, height: 26, borderRadius: 4, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 600, fontFamily: "'Inter',sans-serif", background: 'none', border: 'none', cursor: 'pointer', color: C.muted, transition: 'all 0.12s' }}
              onMouseEnter={e => { e.currentTarget.style.color = C.subtle; e.currentTarget.style.background = 'rgba(51,65,85,0.3)'; }}
              onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.background = 'none'; }}
            >{label}</button>
          ))}
          <div style={{ width: 1, height: 16, background: 'rgba(51,65,85,0.5)', margin: '0 4px' }}/>
          {['H1', 'H2', 'H3'].map(h => (
            <button key={h} style={{ padding: '0 6px', height: 26, borderRadius: 4, display: 'flex', alignItems: 'center', fontSize: 10, fontFamily: "'JetBrains Mono',monospace", background: 'none', border: 'none', cursor: 'pointer', color: C.muted, transition: 'all 0.12s' }}
              onMouseEnter={e => { e.currentTarget.style.color = C.subtle; e.currentTarget.style.background = 'rgba(51,65,85,0.3)'; }}
              onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.background = 'none'; }}
            >{h}</button>
          ))}
          <div style={{ width: 1, height: 16, background: 'rgba(51,65,85,0.5)', margin: '0 4px' }}/>
          {['—', '⌗', '{ }', '⥤'].map((ic, i) => (
            <button key={i} style={{ width: 26, height: 26, borderRadius: 4, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, background: 'none', border: 'none', cursor: 'pointer', color: C.muted, transition: 'all 0.12s' }}
              onMouseEnter={e => { e.currentTarget.style.color = C.subtle; e.currentTarget.style.background = 'rgba(51,65,85,0.3)'; }}
              onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.background = 'none'; }}
            >{ic}</button>
          ))}
          <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, color: C.muted }}>247 words · 4 min read</span>
            <button style={{ padding: '3px 9px', fontSize: 10, borderRadius: 4, background: 'rgba(20,184,166,0.1)', color: C.tealDim, border: `1px solid rgba(20,184,166,0.25)`, cursor: 'pointer', fontFamily: "'Inter',sans-serif", fontWeight: 500 }}>Preview</button>
          </div>
        </div>

        {/* Note body */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '32px 48px', maxWidth: 740, width: '100%', margin: '0 auto' }}>
          {/* Category breadcrumb */}
          {activeCat && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 16 }}>
              <div style={{ width: 8, height: 8, borderRadius: '50%', backgroundColor: activeCat.color }}/>
              <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, color: activeCat.color, textTransform: 'capitalize' }}>{activeCat.label}</span>
            </div>
          )}

          <h1 style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 26, fontWeight: 800, color: C.text, margin: '0 0 6px', letterSpacing: '-0.025em' }}>The Forgetting Curve</h1>

          <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 28, paddingBottom: 20, borderBottom: `1px solid rgba(51,65,85,0.4)` }}>
            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, color: C.muted }}>Created Jan 15, 2024</span>
            <span style={{ color: C.muted, opacity: 0.4 }}>·</span>
            <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, color: C.muted }}>Modified 2h ago</span>
            {/* Linked notes summary */}
            <div style={{ marginLeft: 4, display: 'flex', gap: 5, alignItems: 'center' }}>
              <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: C.muted, padding: '2px 6px', borderRadius: 3, backgroundColor: 'rgba(20,184,166,0.08)', border: '1px solid rgba(20,184,166,0.15)' }}>
                ↔ 1 bidirectional
              </span>
              <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: C.muted, padding: '2px 6px', borderRadius: 3, backgroundColor: 'rgba(99,102,241,0.08)', border: '1px solid rgba(99,102,241,0.15)' }}>
                → 2 unidirectional
              </span>
            </div>
          </div>

          <div style={{ lineHeight: 1.75 }}>
            <p style={{ fontFamily: "'Inter',sans-serif", fontSize: 14, color: '#94a3b8', marginBottom: 20 }}>
              <strong style={{ color: C.text, fontWeight: 600 }}>Hermann Ebbinghaus</strong> (1885) demonstrated that memory retention follows an exponential decay function over time, without deliberate review or reinforcement strategies.
            </p>

            <h2 style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 17, fontWeight: 700, color: C.text, margin: '28px 0 12px', letterSpacing: '-0.01em' }}>Core Mechanism</h2>
            <p style={{ fontFamily: "'Inter',sans-serif", fontSize: 14, color: '#94a3b8', marginBottom: 14 }}>
              The hippocampus initially encodes episodic memories through <strong style={{ color: C.subtle }}>long-term potentiation (LTP)</strong>, a synaptic strengthening mechanism. Without reactivation, these synaptic connections weaken through:
            </p>
            <ul style={{ margin: '0 0 20px 20px', padding: 0 }}>
              {['Passive decay of unused neural pathways', 'Interference from competing memory traces', 'Reconsolidation failures during sleep disruption'].map((item, i) => (
                <li key={i} style={{ fontFamily: "'Inter',sans-serif", fontSize: 14, color: '#94a3b8', marginBottom: 6 }}>{item}</li>
              ))}
            </ul>

            <h2 style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 17, fontWeight: 700, color: C.text, margin: '28px 0 12px', letterSpacing: '-0.01em' }}>The Retention Formula</h2>
            <div style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 13, color: C.tealDim, backgroundColor: 'rgba(20,184,166,0.06)', border: `1px solid rgba(20,184,166,0.18)`, borderLeft: `3px solid ${C.teal}`, padding: '12px 16px', borderRadius: '0 6px 6px 0', marginBottom: 20, letterSpacing: '0.03em' }}>
              R = e<sup style={{ fontSize: 10 }}>(-t/S)</sup>
              <div style={{ fontSize: 11, color: C.muted, fontWeight: 400, marginTop: 6 }}>R = retention · t = time elapsed · S = memory stability index</div>
            </div>

            <h2 style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 17, fontWeight: 700, color: C.text, margin: '28px 0 12px', letterSpacing: '-0.01em' }}>Key Findings</h2>
            <ol style={{ margin: '0 0 20px 20px', padding: 0 }}>
              {[
                <><strong style={{ color: C.subtle }}>~77%</strong> of new information is forgotten within 24 hours</>,
                <>The curve is steepest in the first <strong style={{ color: C.subtle }}>20 minutes</strong> post-encoding</>,
                <>Emotional salience (amygdala activation) significantly flattens the decay curve</>,
              ].map((item, i) => (
                <li key={i} style={{ fontFamily: "'Inter',sans-serif", fontSize: 14, color: '#94a3b8', marginBottom: 6 }}>{item}</li>
              ))}
            </ol>

            <blockquote style={{ borderLeft: `2px solid ${C.teal}`, paddingLeft: 16, margin: '24px 0', fontStyle: 'italic', fontSize: 13, color: '#64748b', lineHeight: 1.7 }}>
              "Each repetition retrieves a memory and reconsolidates it at a higher stability level, effectively resetting the forgetting clock." — Bjork, 2011
            </blockquote>

            <p style={{ fontFamily: "'Inter',sans-serif", fontSize: 14, color: '#94a3b8', marginBottom: 20 }}>
              <strong style={{ color: C.subtle }}>Active retrieval</strong> (rather than passive re-reading) produces <em>desirable difficulties</em> that strengthen memory traces more robustly than massed practice.
            </p>
          </div>
        </div>
      </main>

      {/* ── AI Sidebar ── */}
      <aside style={{ flexShrink: 0, width: 284, display: 'flex', flexDirection: 'column', borderLeft: `1px solid ${C.border}`, backgroundColor: C.sidebar, overflow: 'hidden' }}>
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px', borderBottom: `1px solid ${C.border}`, flexShrink: 0 }}>
          <div style={{ width: 7, height: 7, borderRadius: '50%', backgroundColor: C.teal, boxShadow: `0 0 7px ${C.teal}`, animation: 'pulse-dot 2.5s ease-in-out infinite' }}/>
          <span style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 12, fontWeight: 700, color: C.subtle }}>AI Assistant</span>
          <span style={{ marginLeft: 'auto', fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: C.muted, backgroundColor: 'rgba(51,65,85,0.4)', padding: '2px 6px', borderRadius: 3 }}>GPT-4o</span>
        </div>

        {/* Note context pill */}
        <div style={{ flexShrink: 0, padding: '10px 12px 0' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '6px 10px', borderRadius: 8, backgroundColor: 'rgba(20,184,166,0.07)', border: '1px solid rgba(20,184,166,0.2)' }}>
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
              <rect x="1" y="1" width="8" height="8" rx="1.2" stroke={C.teal} strokeWidth="0.9"/>
              <line x1="3" y1="3.8" x2="7" y2="3.8" stroke={C.teal} strokeWidth="0.7"/>
              <line x1="3" y1="5.5" x2="6" y2="5.5" stroke={C.teal} strokeWidth="0.7"/>
            </svg>
            <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, color: C.tealDim, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              Analyzing: The Forgetting Curve
            </span>
          </div>
        </div>

        {/* Scrollable area */}
        <div style={{ flex: 1, overflowY: 'auto', minHeight: 0 }}>

          {/* ── Recommended Notes ── */}
          <div style={{ padding: '14px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 12 }}>
              <div style={{ width: 20, height: 20, borderRadius: 5, backgroundColor: 'rgba(20,184,166,0.15)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                <svg width="11" height="11" viewBox="0 0 11 11" fill="none">
                  <circle cx="5.5" cy="5.5" r="2.2" stroke={C.teal} strokeWidth="1"/>
                  <line x1="5.5" y1="1" x2="5.5" y2="3.3" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                  <line x1="5.5" y1="7.7" x2="5.5" y2="10" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                  <line x1="1" y1="5.5" x2="3.3" y2="5.5" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                  <line x1="7.7" y1="5.5" x2="10" y2="5.5" stroke={C.teal} strokeWidth="1" strokeLinecap="round"/>
                </svg>
              </div>
              <span style={{ fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 11, fontWeight: 700, color: C.subtle }}>Recommended Notes</span>
              <span style={{ marginLeft: 'auto', fontFamily: "'JetBrains Mono',monospace", fontSize: 9, padding: '2px 5px', borderRadius: 3, backgroundColor: 'rgba(20,184,166,0.12)', color: C.teal }}>5 found</span>
            </div>
            <p style={{ fontFamily: "'Inter',sans-serif", fontSize: 11, color: C.muted, marginBottom: 10 }}>Note-to-note connections with semantic context:</p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {AI_RECOMMENDATIONS.map((rec, i) => {
                const fromNote = noteMap[rec.fromId];
                const toNote = noteMap[rec.toId];
                const fromCat = TAG_CATEGORIES.find(c => c.id === fromNote?.tag);
                const toCat = TAG_CATEGORIES.find(c => c.id === toNote?.tag);
                const isBi = rec.linkType === 'bidirectional';

                return (
                  <div key={i}
                    style={{ padding: '10px 11px', borderRadius: 8, backgroundColor: 'rgba(17,24,39,0.8)', border: `1px solid rgba(51,65,85,0.4)`, cursor: 'pointer', transition: 'border-color 0.15s' }}
                    onMouseEnter={e => (e.currentTarget.style.borderColor = `${rec.color}40`)}
                    onMouseLeave={e => (e.currentTarget.style.borderColor = 'rgba(51,65,85,0.4)')}
                  >
                    {/* Relationship type badge */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 7 }}>
                      {/* Link type icon */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 3, padding: '2px 6px', borderRadius: 4, backgroundColor: `${rec.color}14`, border: `1px solid ${rec.color}28` }}>
                        {isBi ? (
                          <svg width="14" height="8" viewBox="0 0 14 8" fill="none">
                            <line x1="1" y1="4" x2="13" y2="4" stroke={rec.color} strokeWidth="1.1"/>
                            <path d="M2 2l-1.5 2 1.5 2" stroke={rec.color} strokeWidth="1" strokeLinecap="round"/>
                            <path d="M12 2l1.5 2-1.5 2" stroke={rec.color} strokeWidth="1" strokeLinecap="round"/>
                          </svg>
                        ) : (
                          <svg width="14" height="8" viewBox="0 0 14 8" fill="none">
                            <line x1="1" y1="4" x2="10" y2="4" stroke={rec.color} strokeWidth="1.1"/>
                            <path d="M9 2l3 2-3 2" fill={rec.color}/>
                          </svg>
                        )}
                        <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: rec.color, fontWeight: 600 }}>
                          {isBi ? 'Bidirectional' : 'Unidirectional'}
                        </span>
                      </div>
                      <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: rec.color }}>{rec.strength}%</span>
                    </div>

                    {/* Note-to-Note mapping */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 6, flexWrap: 'wrap' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                        <div style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: fromCat?.color || C.teal, flexShrink: 0 }}/>
                        <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, fontWeight: 600, color: C.subtle }}>{fromNote?.title}</span>
                      </div>
                      <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, color: rec.color }}>{isBi ? '↔' : '→'}</span>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                        <div style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: toCat?.color || C.indigo, flexShrink: 0 }}/>
                        <span style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, fontWeight: 600, color: C.subtle }}>{toNote?.title}</span>
                      </div>
                    </div>

                    {/* Semantic type label */}
                    <div style={{ marginBottom: 6 }}>
                      <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, padding: '2px 6px', borderRadius: 4, backgroundColor: `${rec.color}12`, color: rec.color, border: `1px solid ${rec.color}20` }}>
                        {rec.semanticType}
                      </span>
                    </div>

                    {/* Description */}
                    <p style={{ fontFamily: "'Inter',sans-serif", fontSize: 10, color: C.muted, lineHeight: 1.55, margin: 0, marginBottom: 8 }}>{rec.description}</p>

                    {/* Similarity bar + action */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{ flex: 1, height: 2, borderRadius: 1, backgroundColor: 'rgba(51,65,85,0.4)' }}>
                        <div style={{ height: '100%', width: `${rec.strength}%`, borderRadius: 1, background: `linear-gradient(90deg, ${rec.color}, ${rec.color}aa)` }}/>
                      </div>
                      <button
                        style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, padding: '2px 8px', borderRadius: 4, backgroundColor: `${rec.color}12`, color: rec.color, border: `1px solid ${rec.color}30`, cursor: 'pointer', flexShrink: 0, transition: 'opacity 0.15s' }}
                        onMouseEnter={e => (e.currentTarget.style.opacity = '0.7')}
                        onMouseLeave={e => (e.currentTarget.style.opacity = '1')}
                      >{isBi ? '↔ Link' : '→ Link'}</button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Chat thread */}
          {(messages.length > 0 || aiTyping) && (
            <div style={{ borderTop: `1px solid rgba(51,65,85,0.35)`, padding: '12px 12px', display: 'flex', flexDirection: 'column', gap: 10 }}>
              {messages.map((m, i) => (
                <div key={i} style={{ display: 'flex', flexDirection: 'column', alignItems: m.role === 'user' ? 'flex-end' : 'flex-start', gap: 2 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 5, ...(m.role === 'user' ? { flexDirection: 'row-reverse' as const } : {}) }}>
                    {m.role === 'ai' ? (
                      <div style={{ width: 18, height: 18, borderRadius: '50%', background: 'linear-gradient(135deg, #14b8a6, #6366f1)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                        <svg width="9" height="9" viewBox="0 0 9 9" fill="none"><circle cx="4.5" cy="4.5" r="1.8" fill="white"/></svg>
                      </div>
                    ) : (
                      <div style={{ width: 18, height: 18, borderRadius: '50%', background: 'linear-gradient(135deg, #6366f1, #14b8a6)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, fontFamily: "'Plus Jakarta Sans',sans-serif", fontSize: 8, fontWeight: 800, color: 'white' }}>JD</div>
                    )}
                    <span style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: C.muted }}>{m.role === 'ai' ? 'AI' : 'You'}</span>
                  </div>
                  <div style={{
                    maxWidth: '90%', padding: '8px 10px',
                    borderRadius: m.role === 'user' ? '10px 10px 2px 10px' : '10px 10px 10px 2px',
                    backgroundColor: m.role === 'user' ? 'rgba(99,102,241,0.18)' : 'rgba(20,184,166,0.07)',
                    border: `1px solid ${m.role === 'user' ? 'rgba(99,102,241,0.28)' : 'rgba(20,184,166,0.18)'}`,
                    fontFamily: "'Inter',sans-serif", fontSize: 11, color: C.subtle, lineHeight: 1.6,
                  }}>
                    {m.text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).map((part, j) => {
                      if (part.startsWith('**') && part.endsWith('**')) return <strong key={j} style={{ color: C.text, fontWeight: 600 }}>{part.slice(2, -2)}</strong>;
                      if (part.startsWith('*') && part.endsWith('*')) return <em key={j}>{part.slice(1, -1)}</em>;
                      if (part.startsWith('`') && part.endsWith('`')) return <code key={j} style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 10, backgroundColor: 'rgba(51,65,85,0.5)', padding: '1px 4px', borderRadius: 3, color: C.tealDim }}>{part.slice(1, -1)}</code>;
                      return part;
                    })}
                  </div>
                </div>
              ))}
              {aiTyping && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <div style={{ width: 18, height: 18, borderRadius: '50%', background: 'linear-gradient(135deg, #14b8a6, #6366f1)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    <svg width="9" height="9" viewBox="0 0 9 9" fill="none"><circle cx="4.5" cy="4.5" r="1.8" fill="white"/></svg>
                  </div>
                  <div style={{ display: 'flex', gap: 3, padding: '8px 12px', borderRadius: '10px 10px 10px 2px', backgroundColor: 'rgba(20,184,166,0.07)', border: '1px solid rgba(20,184,166,0.15)' }}>
                    {[0, 1, 2].map(d => (
                      <div key={d} style={{ width: 5, height: 5, borderRadius: '50%', backgroundColor: C.teal, animation: `pulse-dot 1.2s ease-in-out ${d * 0.2}s infinite` }}/>
                    ))}
                  </div>
                </div>
              )}
              <div ref={messagesEndRef}/>
            </div>
          )}
        </div>

        {/* ── Chat input bar ── */}
        <div style={{ flexShrink: 0, borderTop: `1px solid ${C.border}`, padding: '10px 12px', backgroundColor: C.sidebar }}>
          {messages.length === 0 && (
            <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginBottom: 8 }}>
              {['Summarize', 'Suggest links', 'Split note', 'Add tags'].map(p => (
                <button key={p} onClick={() => setChatInput(p)}
                  style={{ padding: '3px 8px', borderRadius: 20, fontSize: 10, fontFamily: "'Inter',sans-serif", cursor: 'pointer', backgroundColor: 'rgba(30,41,59,0.8)', color: C.muted, border: `1px solid rgba(51,65,85,0.45)`, transition: 'all 0.15s' }}
                  onMouseEnter={e => { e.currentTarget.style.color = C.tealDim; e.currentTarget.style.borderColor = 'rgba(20,184,166,0.3)'; }}
                  onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.borderColor = 'rgba(51,65,85,0.45)'; }}
                >{p}</button>
              ))}
            </div>
          )}
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, padding: '8px 10px', borderRadius: 10, backgroundColor: 'rgba(17,24,39,0.9)', border: `1px solid rgba(51,65,85,0.5)`, transition: 'border-color 0.15s' }}
            onFocusCapture={e => (e.currentTarget.style.borderColor = 'rgba(20,184,166,0.4)')}
            onBlurCapture={e => (e.currentTarget.style.borderColor = 'rgba(51,65,85,0.5)')}
          >
            <textarea rows={1} placeholder="Ask AI about this note…"
              value={chatInput}
              onChange={e => { setChatInput(e.target.value); e.target.style.height = 'auto'; e.target.style.height = Math.min(e.target.scrollHeight, 100) + 'px'; }}
              onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); } }}
              style={{ flex: 1, background: 'none', border: 'none', outline: 'none', resize: 'none', overflow: 'hidden', fontFamily: "'Inter',sans-serif", fontSize: 12, color: C.text, lineHeight: 1.5, caretColor: C.teal, minHeight: 20, maxHeight: 100 }}
            />
            <button onClick={sendMessage} disabled={!chatInput.trim()}
              style={{ width: 28, height: 28, borderRadius: 7, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: chatInput.trim() ? 'linear-gradient(135deg, #14b8a6, #6366f1)' : 'rgba(51,65,85,0.3)', border: 'none', cursor: chatInput.trim() ? 'pointer' : 'default', transition: 'all 0.15s', boxShadow: chatInput.trim() ? '0 2px 8px rgba(20,184,166,0.25)' : 'none' }}
            >
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                <path d="M1 6h10M6 1l5 5-5 5" stroke="white" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </button>
          </div>
          <div style={{ fontFamily: "'JetBrains Mono',monospace", fontSize: 9, color: 'rgba(51,65,85,0.7)', marginTop: 5, textAlign: 'center' }}>Enter to send · Shift+Enter for new line</div>
        </div>
      </aside>
    </div>
  );
}
