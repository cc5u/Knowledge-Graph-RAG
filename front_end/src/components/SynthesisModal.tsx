import { useState } from 'react';


const SELECTED_ZETTELS = [
  { id: 'Z-0042', title: 'Stress Responses', cat: 'health',       color: '#f43f5e' },
  { id: 'Z-0017', title: 'Sleep Deprivation', cat: 'health',      color: '#f43f5e' },
  { id: 'Z-0031', title: 'Forgetting Curve',  cat: 'neuroscience',color: '#14b8a6' },
];

/* Mini static background graph ------------------------------------------------ */
const BG_NODES = [
  {x:140,y:180,r:12,c:'#14b8a6'},{x:280,y:120,r:10,c:'#6366f1'},{x:420,y:200,r:14,c:'#14b8a6'},
  {x:550,y:140,r:10,c:'#10b981'},{x:680,y:220,r:12,c:'#6366f1'},{x:780,y:160,r:9,c:'#f43f5e'},
  {x:900,y:210,r:11,c:'#f59e0b'},{x:200,y:340,r:10,c:'#f43f5e'},{x:360,y:380,r:12,c:'#14b8a6'},
  {x:500,y:320,r:9,c:'#6366f1'}, {x:640,y:380,r:13,c:'#f43f5e'},{x:820,y:340,r:10,c:'#14b8a6'},
  {x:960,y:310,r:9,c:'#10b981'},{x:100,y:460,r:11,c:'#6366f1'},{x:300,y:500,r:9,c:'#14b8a6'},
  {x:480,y:480,r:12,c:'#f59e0b'},{x:700,y:500,r:10,c:'#6366f1'},{x:900,y:470,r:11,c:'#f43f5e'},
];
const BG_EDGES = [
  [0,2],[1,2],[2,4],[3,4],[4,5],[5,6],[6,7],[0,7],[7,8],[2,8],[8,9],[9,10],[10,11],[4,11],[11,12],
  [13,7],[13,14],[14,8],[14,15],[15,9],[15,16],[16,10],[16,17],[5,17],[6,12],
];

function GraphBg() {
  return (
    <svg width="100%" height="100%" viewBox="0 0 1100 580" preserveAspectRatio="xMidYMid slice" style={{ position:'absolute',inset:0 }}>
      {BG_EDGES.map(([a,b],i)=>{
        const n1=BG_NODES[a],n2=BG_NODES[b];
        const mx=(n1.x+n2.x)/2,my=(n1.y+n2.y)/2;
        const dx=n2.x-n1.x,dy=n2.y-n1.y,len=Math.sqrt(dx*dx+dy*dy)||1;
        const cx=mx-dy/len*len*0.2,cy=my+dx/len*len*0.2;
        return <path key={i} d={`M${n1.x} ${n1.y} Q${cx} ${cy} ${n2.x} ${n2.y}`} fill="none" stroke="rgba(51,65,85,0.35)" strokeWidth="1"/>;
      })}
      {BG_NODES.map((n,i)=>(
        <g key={i}>
          <circle cx={n.x} cy={n.y} r={n.r+6} fill={n.c} opacity={0.06}/>
          <circle cx={n.x} cy={n.y} r={n.r} fill={n.c} opacity={0.55}/>
          <circle cx={n.x} cy={n.y} r={n.r*0.35} fill="white" opacity={0.5}/>
        </g>
      ))}
    </svg>
  );
}

export default function SynthesisModal() {
  const [saved, setSaved] = useState(false);
  const [exported, setExported] = useState(false);

  return (
    <div style={{ position:'relative', width:'100%', height:'100%', overflow:'hidden', backgroundColor:'#090e1c' }}>
      {/* Background graph */}
      <div style={{ position:'absolute', inset:0, filter:'blur(3px)', opacity:0.65 }}
        className="graph-bg">
        <GraphBg/>
      </div>
      {/* Dark overlay */}
      <div style={{ position:'absolute', inset:0, backgroundColor:'rgba(9,14,28,0.62)' }}/>

      {/* Modal */}
      <div style={{ position:'absolute', inset:0, display:'flex', alignItems:'center', justifyContent:'center', padding:24 }}>
        <div className="glass-modal" style={{
          width:'100%', maxWidth:720, maxHeight:'calc(100vh - 120px)',
          borderRadius:18, display:'flex', flexDirection:'column',
          animation:'fadeInUp 0.35s cubic-bezier(.4,0,.2,1)',
          overflow:'hidden',
        }}>
          {/* Modal header */}
          <div style={{ flexShrink:0, display:'flex', alignItems:'center', justifyContent:'space-between', padding:'16px 22px', borderBottom:'1px solid rgba(20,184,166,0.18)' }}>
            <div style={{ display:'flex', alignItems:'center', gap:10 }}>
              <div style={{ width:32, height:32, borderRadius:8, background:'linear-gradient(135deg, rgba(20,184,166,0.25), rgba(99,102,241,0.2))', border:'1px solid rgba(20,184,166,0.3)', display:'flex', alignItems:'center', justifyContent:'center' }}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                  <circle cx="8" cy="8" r="5.5" stroke="#14b8a6" strokeWidth="1.2"/>
                  <path d="M5 8c0-1.66 1.34-3 3-3s3 1.34 3 3" stroke="#2dd4bf" strokeWidth="1.2" strokeLinecap="round"/>
                  <circle cx="8" cy="8" r="1.5" fill="#14b8a6"/>
                </svg>
              </div>
              <div>
                <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:800, color:'#e2e8f0', letterSpacing:'-0.015em' }}>AI Dynamic Synthesis Summary</div>
                <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#475569', marginTop:1 }}>GPT-4o · 3 zettels · generated 12s ago</div>
              </div>
            </div>
            <div style={{ display:'flex', alignItems:'center', gap:8 }}>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, padding:'3px 8px', borderRadius:5, backgroundColor:'rgba(20,184,166,0.1)', color:'#14b8a6', border:'1px solid rgba(20,184,166,0.2)' }}>Auto-synthesized</span>
              <button style={{ width:28, height:28, borderRadius:6, backgroundColor:'rgba(51,65,85,0.3)', border:'1px solid rgba(51,65,85,0.4)', color:'#64748b', cursor:'pointer', display:'flex', alignItems:'center', justifyContent:'center', fontSize:14 }}>✕</button>
            </div>
          </div>

          {/* Selected zettels */}
          <div style={{ flexShrink:0, padding:'12px 22px', borderBottom:'1px solid rgba(51,65,85,0.3)', backgroundColor:'rgba(9,14,28,0.3)' }}>
            <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#475569', letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:8 }}>Selected Notes</div>
            <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
              {SELECTED_ZETTELS.map((z,i) => (
                <div key={i} style={{ display:'flex', alignItems:'center', gap:7, padding:'5px 10px', borderRadius:7, backgroundColor:`${z.color}12`, border:`1px solid ${z.color}28` }}>
                  <div style={{ width:7, height:7, borderRadius:'50%', backgroundColor:z.color }}/>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#64748b' }}>{z.id}</span>
                  <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, fontWeight:600, color:'#94a3b8' }}>{z.title}</span>
                  <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:z.color, textTransform:'capitalize' }}>{z.cat}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Synthesis content */}
          <div style={{ flex:1, overflowY:'auto', padding:'20px 24px' }}>
            {/* H1 */}
            <h1 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:20, fontWeight:800, color:'#e2e8f0', margin:'0 0 6px', letterSpacing:'-0.02em' }}>
              Stress, Memory, and Cognitive Resilience
            </h1>
            <p style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:'#475569', marginBottom:20 }}>
              Synthesis of 3 atomic notes · 847 tokens analyzed
            </p>

            {/* H2 */}
            <h2 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:700, color:'#cbd5e1', margin:'0 0 10px', letterSpacing:'-0.01em', display:'flex', alignItems:'center', gap:8 }}>
              <span style={{ width:3, height:14, borderRadius:2, backgroundColor:'#14b8a6', display:'inline-block', flexShrink:0 }}/>
              Converging Mechanisms
            </h2>
            <p style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:'#94a3b8', lineHeight:1.75, marginBottom:16 }}>
              Chronic stress elevates cortisol, which directly impairs hippocampal neurogenesis and attenuates long-term potentiation — the same synaptic mechanism underlying memory consolidation described in the Forgetting Curve note. This creates a compounding feedback: poor encoding accelerates forgetting, which increases perceived failure, which sustains the stress response.
            </p>
            <p style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:'#94a3b8', lineHeight:1.75, marginBottom:22 }}>
              Sleep deprivation compounds this cascade by suppressing REM-stage memory consolidation. The hippocampus relies on slow-wave and REM sleep to transfer short-term traces to cortical long-term storage. Disrupted sleep effectively prevents the memory stabilization that counteracts Ebbinghaus's decay curve.
            </p>

            <h2 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:15, fontWeight:700, color:'#cbd5e1', margin:'0 0 10px', letterSpacing:'-0.01em', display:'flex', alignItems:'center', gap:8 }}>
              <span style={{ width:3, height:14, borderRadius:2, backgroundColor:'#f43f5e', display:'inline-block', flexShrink:0 }}/>
              Contradictions &amp; Tensions
            </h2>
            <p style={{ fontFamily:"'Inter',sans-serif", fontSize:13, color:'#94a3b8', lineHeight:1.75, marginBottom:22 }}>
              A productive tension emerges: moderate acute stress (eustress) can enhance encoding via norepinephrine-mediated amygdala activation, while chronic stress degrades it. This suggests the relationship is non-linear and context-dependent — the Z-0042 note focuses on chronic effects without distinguishing acute eustress windows, which is a gap worth exploring.
            </p>

            {/* Key Takeaways */}
            <div style={{ padding:'14px 16px', borderRadius:10, backgroundColor:'rgba(20,184,166,0.06)', border:'1px solid rgba(20,184,166,0.18)', marginBottom:8 }}>
              <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#14b8a6', letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:10 }}>Key Takeaways</div>
              <div style={{ display:'flex', flexDirection:'column', gap:7 }}>
                {[
                  'Stress→cortisol→LTP impairment creates a direct mechanistic link to the forgetting curve.',
                  'Sleep deprivation blocks REM consolidation, negating the benefits of spaced repetition.',
                  'Acute vs. chronic stress distinction is missing from current notes — high-value gap.',
                  'Intervention priority: sleep optimization before cognitive training to maximize retention gains.',
                ].map((t,i) => (
                  <div key={i} style={{ display:'flex', gap:8, alignItems:'flex-start' }}>
                    <div style={{ width:16, height:16, borderRadius:4, backgroundColor:'rgba(20,184,166,0.15)', flexShrink:0, display:'flex', alignItems:'center', justifyContent:'center', marginTop:1 }}>
                      <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:'#14b8a6', fontWeight:700 }}>{i+1}</span>
                    </div>
                    <span style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:'#94a3b8', lineHeight:1.6 }}>{t}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Suggested links */}
            <div style={{ marginTop:16 }}>
              <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:'#475569', letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:8 }}>Suggested Links</div>
              <div style={{ display:'flex', gap:6, flexWrap:'wrap' }}>
                {['[[REM Sleep]]','[[Cortisol Impact]]','[[Active Recall]]','[[Spaced Repetition]]','[[Hippocampus Role]]'].map(l => (
                  <span key={l} style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, padding:'3px 9px', borderRadius:4, backgroundColor:'rgba(99,102,241,0.1)', color:'#818cf8', border:'1px solid rgba(99,102,241,0.2)', cursor:'pointer' }}>{l}</span>
                ))}
              </div>
            </div>
          </div>

          {/* Footer CTA */}
          <div style={{ flexShrink:0, display:'flex', alignItems:'center', justifyContent:'space-between', padding:'14px 22px', borderTop:'1px solid rgba(51,65,85,0.3)', backgroundColor:'rgba(9,14,28,0.4)' }}>
            <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:'#334155' }}>
              ~1,240 tokens · Synthesis v3.1
            </div>
            <div style={{ display:'flex', gap:10 }}>
              <button
                onClick={() => { setExported(true); setTimeout(() => setExported(false), 2000); }}
                style={{
                  padding:'8px 18px', borderRadius:8, fontSize:12, fontFamily:"'Inter',sans-serif", fontWeight:600, cursor:'pointer',
                  color: exported ? '#64748b' : '#94a3b8',
                  backgroundColor:'transparent',
                  border:`1.5px solid ${exported ? '#334155' : 'rgba(51,65,85,0.6)'}`,
                  transition:'all 0.2s',
                }}
              >{exported ? 'Exported ✓' : 'Export'}</button>
              <button
                onClick={() => { setSaved(true); setTimeout(() => setSaved(false), 2000); }}
                style={{
                  padding:'8px 22px', borderRadius:8, fontSize:12, fontFamily:"'Inter',sans-serif", fontWeight:700, cursor:'pointer',
                  color:'white',
                  backgroundColor: saved ? '#059669' : '#10b981',
                  border:'none',
                  boxShadow: saved ? 'none' : '0 4px 14px rgba(16,185,129,0.3)',
                  transition:'all 0.2s',
                }}
              >{saved ? 'Saved! ✓' : 'Save as New Zettel'}</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
