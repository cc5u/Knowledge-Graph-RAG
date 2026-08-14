import { useState } from 'react';
import KnowledgeGraph from './components/KnowledgeGraph';
import NoteViewer from './components/NoteViewer';
import OCRPipeline from './components/OCRPipeline';
import { GraphDataProvider } from './api';

type Screen = 'graph' | 'upload';

const NAV: { id: Screen; label: string }[] = [
  { id: 'graph',  label: 'Knowledge Graph' },
  { id: 'upload', label: 'Upload Note' },
];

const S = {
  root: { display: 'flex', flexDirection: 'column' as const, height: '100vh', backgroundColor: '#090e1c', overflow: 'hidden' },
  nav: {
    flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    padding: '0 20px', height: '46px',
    borderBottom: '1px solid rgba(51,65,85,0.6)',
    backgroundColor: 'rgba(9,14,28,0.98)',
    backdropFilter: 'blur(24px)', zIndex: 100,
  },
  logo:    { display: 'flex', alignItems: 'center', gap: 10 },
  logoIcon: {
    width: 26, height: 26, borderRadius: 6,
    background: 'linear-gradient(135deg, #14b8a6 0%, #6366f1 100%)',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    boxShadow: '0 0 14px rgba(20,184,166,0.35)',
  },
  logoText: { fontFamily: "'Plus Jakarta Sans', sans-serif", fontSize: 13, fontWeight: 700, color: '#e2e8f0', letterSpacing: '-0.02em' },
  logoVer:  { fontFamily: "'JetBrains Mono', monospace", fontSize: 9, color: '#334155', marginLeft: 2 },
  tabs:    { display: 'flex', alignItems: 'center', gap: 2 },
  right:   { display: 'flex', alignItems: 'center', gap: 14 },
  aiDot:   { display: 'flex', alignItems: 'center', gap: 6 },
  aiDotInner: { width: 6, height: 6, borderRadius: '50%', backgroundColor: '#14b8a6', animation: 'pulse-dot 2.2s ease-in-out infinite' },
  aiLabel: { fontFamily: "'JetBrains Mono', monospace", fontSize: 10, color: '#334155' },
  avatar:  {
    width: 28, height: 28, borderRadius: '50%',
    background: 'linear-gradient(135deg, #6366f1 0%, #14b8a6 100%)',
    display: 'flex', alignItems: 'center', justifyContent: 'center',
    fontFamily: "'Plus Jakarta Sans', sans-serif", fontSize: 10, fontWeight: 800, color: 'white', cursor: 'pointer',
  },
  content: { flex: 1, overflow: 'hidden' },
};

export default function App() {
  return (
    <GraphDataProvider>
      <Shell />
    </GraphDataProvider>
  );
}

function Shell() {
  const [screen, setScreen]           = useState<Screen>('graph');
  const [selectedNoteId, setSelectedNoteId] = useState<string | null>(null);

  const handleNoteClick = (noteId: string) => {
    setSelectedNoteId(noteId);
  };

  const handleUploadComplete = () => {
    setScreen('graph');
  };

  return (
    <div style={S.root}>
      <nav style={S.nav}>
        <div style={S.logo}>
          <div style={S.logoIcon}>
            <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
              <circle cx="6.5" cy="6.5" r="2" fill="white"/>
              <circle cx="1.8" cy="6.5" r="1" fill="white" opacity="0.55"/>
              <circle cx="11.2" cy="6.5" r="1" fill="white" opacity="0.55"/>
              <circle cx="6.5" cy="1.8" r="1" fill="white" opacity="0.55"/>
              <circle cx="6.5" cy="11.2" r="1" fill="white" opacity="0.55"/>
            </svg>
          </div>
          <span style={S.logoText}>Zettelkasten AI</span>
          <span style={S.logoVer}>v2.4</span>
        </div>

        <div style={S.tabs}>
          {NAV.map(item => {
            const active = screen === item.id;
            return (
              <button
                key={item.id}
                onClick={() => { setScreen(item.id); if (item.id === 'graph') setSelectedNoteId(null); }}
                style={{
                  display: 'flex', alignItems: 'center', gap: 6,
                  padding: '5px 12px', borderRadius: 6,
                  fontSize: 12, fontFamily: "'Inter', sans-serif", fontWeight: 500,
                  cursor: 'pointer', transition: 'all 0.15s ease',
                  color: active ? '#2dd4bf' : '#475569',
                  backgroundColor: active ? 'rgba(20,184,166,0.1)' : 'transparent',
                  border: active ? '1px solid rgba(20,184,166,0.22)' : '1px solid transparent',
                  outline: 'none',
                }}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <div style={S.right}>
          <div style={S.aiDot}>
            <div style={S.aiDotInner}/>
            <span style={S.aiLabel}>AI Connected</span>
          </div>
          <div style={S.avatar}>JD</div>
        </div>
      </nav>

      <div style={S.content}>
        {screen === 'graph' && !selectedNoteId && <KnowledgeGraph onNoteClick={handleNoteClick} />}
        {screen === 'graph' && selectedNoteId  && <NoteViewer noteId={selectedNoteId} onBack={() => setSelectedNoteId(null)} />}
        {screen === 'upload' && <OCRPipeline onUploadComplete={handleUploadComplete} />}
      </div>
    </div>
  );
}
