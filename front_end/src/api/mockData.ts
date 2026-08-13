/**
 * Seed data for the mock back-end.
 *
 * This is the hard-coded content that used to live inside the components. It is
 * shaped exactly like a real back-end response, so swapping in the HTTP client
 * changes nothing else in the app.
 */

import type { ApiAtomicNote, ApiCategory, ApiGraph } from './types';

export const MOCK_CATEGORIES: ApiCategory[] = [
  { id: 'neuroscience', label: 'Neuroscience',     color: '#14b8a6' },
  { id: 'learning',     label: 'Learning Methods', color: '#6366f1' },
  { id: 'psychology',   label: 'Psychology',       color: '#f59e0b' },
  { id: 'health',       label: 'Health & Sleep',   color: '#f43f5e' },
];

export const MOCK_GRAPH: ApiGraph = {
  categories: MOCK_CATEGORIES,
  // `weight` maps to node radius as r = 9 + 9·weight (see api/graphModel.ts).
  nodes: [
    { id:'fc',    label:'Forgetting Curve',      category:'neuroscience', weight:1.00, x:510, y:290 },
    { id:'ar',    label:'Active Recall',          category:'learning',     weight:0.67, x:680, y:178 },
    { id:'sr',    label:'Spaced Repetition',      category:'learning',     weight:0.67, x:718, y:338 },
    { id:'mc',    label:'Memory Consolidation',   category:'neuroscience', weight:0.56, x:352, y:198 },
    { id:'sd',    label:'Sleep Deprivation',      category:'health',       weight:0.44, x:236, y:410 },
    { id:'str',   label:'Stress Responses',       category:'health',       weight:0.33, x:148, y:264 },
    { id:'hip',   label:'Hippocampus Role',       category:'neuroscience', weight:0.56, x:318, y:106 },
    { id:'ltp',   label:'Long-term Potentiation', category:'neuroscience', weight:0.33, x:470, y:122 },
    { id:'wm',    label:'Working Memory',         category:'neuroscience', weight:0.22, x:208, y:162 },
    { id:'cl',    label:'Cognitive Load',         category:'psychology',   weight:0.33, x:508, y:452 },
    { id:'fs',    label:'Flow State',             category:'psychology',   weight:0.22, x:797, y:148 },
    { id:'inter', label:'Interleaving',           category:'learning',     weight:0.11, x:817, y:272 },
    { id:'dd',    label:'Desirable Difficulties', category:'learning',     weight:0.22, x:778, y:425 },
    { id:'rem',   label:'REM Sleep',              category:'health',       weight:0.33, x:138, y:362 },
    { id:'cort',  label:'Cortisol Impact',        category:'health',       weight:0.11, x: 82, y:304 },
    { id:'rp',    label:'Retrieval Practice',     category:'learning',     weight:0.22, x:672, y:462 },
    { id:'meta',  label:'Metacognition',          category:'psychology',   weight:0.11, x:894, y:188 },
    { id:'sp',    label:'Synaptic Plasticity',    category:'neuroscience', weight:0.11, x:378, y:348 },
    { id:'attn',  label:'Attention Span',         category:'psychology',   weight:0.11, x:856, y:460 },
  ],
  edges: [
    /* Bidirectional — peer relationships */
    { source:'fc',   target:'ar',    weight:0.92, type:'bidirectional',  label:'Mutual Causality' },
    { source:'ar',   target:'sr',    weight:0.88, type:'bidirectional',  label:'Mutual Causality' },
    { source:'hip',  target:'ltp',   weight:0.87, type:'bidirectional',  label:'Co-Dependent' },
    { source:'sp',   target:'ltp',   weight:0.72, type:'bidirectional',  label:'Co-Dependent' },
    { source:'sd',   target:'str',   weight:0.76, type:'bidirectional',  label:'Amplifies' },
    { source:'str',  target:'cort',  weight:0.85, type:'bidirectional',  label:'Mutual Influence' },
    { source:'cl',   target:'meta',  weight:0.78, type:'bidirectional',  label:'Regulates' },
    { source:'cl',   target:'fs',    weight:0.62, type:'bidirectional',  label:'Contradiction' },
    { source:'fs',   target:'inter', weight:0.68, type:'bidirectional',  label:'Amplifies' },
    /* Unidirectional — directed relationships */
    { source:'fc',   target:'mc',    weight:0.85, type:'unidirectional', label:'Causal Mechanism' },
    { source:'fc',   target:'ltp',   weight:0.80, type:'unidirectional', label:'Neurological Basis' },
    { source:'fc',   target:'sr',    weight:0.82, type:'unidirectional', label:'Informs' },
    { source:'fc',   target:'sd',    weight:0.70, type:'unidirectional', label:'Worsened by' },
    { source:'ar',   target:'rp',    weight:0.82, type:'unidirectional', label:'Prerequisite' },
    { source:'ar',   target:'dd',    weight:0.70, type:'unidirectional', label:'Produces' },
    { source:'mc',   target:'rem',   weight:0.82, type:'unidirectional', label:'Requires' },
    { source:'mc',   target:'hip',   weight:0.88, type:'unidirectional', label:'Mediated by' },
    { source:'sd',   target:'rem',   weight:0.88, type:'unidirectional', label:'Inhibits' },
    { source:'sd',   target:'mc',    weight:0.68, type:'unidirectional', label:'Inhibits' },
    { source:'str',  target:'wm',    weight:0.71, type:'unidirectional', label:'Inhibits' },
    { source:'ltp',  target:'ar',    weight:0.74, type:'unidirectional', label:'Enables' },
    { source:'hip',  target:'wm',    weight:0.72, type:'unidirectional', label:'Sub-concept' },
    { source:'sr',   target:'dd',    weight:0.75, type:'unidirectional', label:'Applies' },
    { source:'fs',   target:'attn',  weight:0.65, type:'unidirectional', label:'Prerequisite' },
    { source:'inter',target:'dd',    weight:0.72, type:'unidirectional', label:'Supports' },
    { source:'rem',  target:'ltp',   weight:0.78, type:'unidirectional', label:'Consolidates via' },
    { source:'rp',   target:'dd',    weight:0.68, type:'unidirectional', label:'Produces' },
    { source:'attn', target:'cl',    weight:0.64, type:'unidirectional', label:'Constrains' },
  ],
};

/** Atomic notes the mock "knowledge extraction" returns for any upload. */
export const MOCK_ATOMIC_NOTES: ApiAtomicNote[] = [
  {
    id: 'atomic-0',
    title: 'Ebbinghaus Forgetting Curve: Exponential Decay Formula',
    summary:
      'Hermann Ebbinghaus (1885) demonstrated that memory retention decays exponentially over time. The decay rate is steepest in the first 20 minutes after learning.',
    content:
      "The Forgetting Curve describes how memory retention declines exponentially after initial encoding. The mathematical model is R = e^(−t/S), where R is memory retention (0–1), t is time since learning, and S is the stability of the memory trace.\n\nKey findings:\n- 50% of new information is forgotten within 1 hour\n- 70% is lost within 24 hours\n- Steepest drop occurs in the first 20 minutes\n- Stability S increases with each successful retrieval",
    tags: ['Neuroscience', 'Memory', 'Ebbinghaus'],
    category: 'neuroscience',
    links: [{ source: 'atomic-0', target: 'fc', type: 'bidirectional', weight: 0.9, label: 'Extends' }],
  },
  {
    id: 'atomic-1',
    title: 'Spaced Repetition: Optimal Review Scheduling from Forgetting Curve',
    summary:
      'Spaced repetition schedules review sessions at exponentially increasing intervals derived directly from the Ebbinghaus forgetting curve formula R = e^(−t/S).',
    content:
      'Spaced repetition exploits the forgetting curve by scheduling reviews just before the memory falls below a target retention threshold (typically 90%). As each review resets the decay clock and increases memory stability S, the interval between reviews can safely grow.\n\nTypical initial intervals: 1 day → 3 days → 7 days → 21 days → 60 days\n\nSoftware implementations (Anki, SuperMemo SM-2) track individual note stability and adjust intervals per card.',
    tags: ['Learning Methods', 'Spaced Repetition', 'Memory'],
    category: 'learning',
    links: [{ source: 'atomic-1', target: 'sr', type: 'unidirectional', weight: 0.82, label: 'Informs' }],
  },
  {
    id: 'atomic-2',
    title: 'Long-Term Potentiation (LTP) as the Synaptic Basis of Memory',
    summary:
      'Long-term potentiation (LTP) is the persistent strengthening of synaptic connections in response to repeated stimulation — the primary cellular mechanism underlying memory encoding.',
    content:
      "LTP was first described by Bliss & Lømo (1973). It occurs when a synapse is repeatedly activated, causing AMPA receptor upregulation and structural changes that make signal transmission more efficient.\n\nMechanistic steps:\n1. Repeated stimulation causes postsynaptic depolarization\n2. NMDA receptors unblock, allowing Ca²⁺ influx\n3. Ca²⁺ triggers AMPA receptor insertion into the synapse\n4. Synaptic weight increases — the connection is 'strengthened'\n\nLTP is the neurological substrate that the forgetting curve models at the behavioral level.",
    tags: ['Neuroscience', 'LTP', 'Synaptic Plasticity'],
    category: 'neuroscience',
    links: [{ source: 'atomic-2', target: 'ltp', type: 'bidirectional', weight: 0.86, label: 'Co-Dependent' }],
  },
  {
    id: 'atomic-3',
    title: 'Memory Consolidation: System and Synaptic Phases',
    summary:
      'Memory consolidation is the two-phase process by which newly encoded information is stabilized — first at the synaptic level (hours) and then at the system level (weeks to years via hippocampal–cortical transfer).',
    content:
      "Memory consolidation involves two distinct processes:\n\n**Synaptic consolidation** (hours): Protein synthesis-dependent stabilization of LTP at the level of individual synapses. Blocked by protein synthesis inhibitors (e.g., cycloheximide) during the first ~6 hours post-encoding.\n\n**System consolidation** (weeks–years): Gradual transfer of memory traces from the hippocampus to the neocortex during slow-wave sleep (SWS). The hippocampus 'replays' waking experiences during sleep to train cortical networks.\n\nSleep deprivation specifically disrupts system consolidation, accelerating the forgetting curve beyond Ebbinghaus's baseline rates.",
    tags: ['Neuroscience', 'Memory Consolidation', 'Sleep'],
    category: 'neuroscience',
    links: [{ source: 'atomic-3', target: 'mc', type: 'unidirectional', weight: 0.8, label: 'Sub-concept' }],
  },
  {
    id: 'atomic-4',
    title: 'Active Recall vs. Passive Review: Retrieval Practice Effect',
    summary:
      "Actively retrieving information from memory (testing) produces significantly stronger long-term retention than passive re-reading — an effect known as the 'testing effect' or 'retrieval practice effect.'",
    content:
      'Multiple studies (Roediger & Karpicke, 2006) demonstrate that taking a test after learning leads to 50–80% better long-term retention compared to re-reading the same material for the same duration.\n\nWhy it works:\n- Each retrieval attempt re-encodes the memory with increased elaboration\n- Failed retrievals (errors) increase subsequent recall by flagging weak traces\n- Successful retrieval increases memory stability S in the forgetting curve model\n\nPractical implementation: Flashcards, practice problems, self-quizzing, and the Feynman Technique all activate retrieval practice.',
    tags: ['Learning Methods', 'Active Recall', 'Memory'],
    category: 'learning',
    links: [{ source: 'atomic-4', target: 'ar', type: 'bidirectional', weight: 0.84, label: 'Mutual Causality' }],
  },
  {
    id: 'atomic-5',
    title: 'Sleep Deprivation Inhibits Hippocampal Memory Consolidation',
    summary:
      'Sleep deprivation impairs hippocampal-dependent memory consolidation by disrupting slow-wave sleep (SWS) and REM sleep stages required for memory replay and synaptic downscaling.',
    content:
      "The hippocampus consolidates episodic and semantic memories during slow-wave sleep (SWS) through sharp-wave ripples that replay waking experiences. Sleep deprivation interrupts this replay process, preventing the transfer to neocortical storage.\n\nQuantified impact:\n- Even a single night of sleep deprivation reduces next-day declarative memory encoding capacity by ~40% (Walker, 2017)\n- Cortisol elevation from sleep loss further impairs hippocampal LTP\n- REM sleep contributes to procedural memory and emotional memory processing\n\nConnection to forgetting curve: Sleep-deprived individuals show steeper decay curves than Ebbinghaus's baseline — their S (stability) parameter fails to increase with review.",
    tags: ['Health & Sleep', 'Memory', 'Hippocampus'],
    category: 'health',
    links: [{ source: 'atomic-5', target: 'sd', type: 'unidirectional', weight: 0.75, label: 'Sub-concept' }],
  },
  {
    id: 'atomic-6',
    title: 'Cortisol Elevation Impairs Working Memory and Hippocampal LTP',
    summary:
      'Chronically elevated cortisol from stress or sleep deprivation directly suppresses hippocampal neurogenesis and impairs working memory capacity by interfering with prefrontal cortex function.',
    content:
      'Cortisol (the primary glucocorticoid stress hormone) has dual effects on memory:\n\n**Acute cortisol** (moderate, short-term): Can enhance memory consolidation for emotionally salient events (evolutionary survival advantage).\n\n**Chronic cortisol** (elevated baseline): Suppresses hippocampal neurogenesis, reduces synaptic density in the prefrontal cortex (PFC), and impairs LTP induction — resulting in measurable working memory deficits.\n\nMeasured effects: Chronically stressed subjects show 20–30% reduction in digit-span working memory tasks and significantly impaired performance on hippocampus-dependent spatial navigation tasks.',
    tags: ['Psychology', 'Cortisol', 'Working Memory'],
    category: 'psychology',
    links: [{ source: 'atomic-6', target: 'cort', type: 'unidirectional', weight: 0.7, label: 'Causal' }],
  },
  {
    id: 'atomic-7',
    title: 'Cognitive Load Theory: Limits on Working Memory Capacity',
    summary:
      'Cognitive Load Theory (Sweller, 1988) proposes that working memory has a fixed capacity of approximately 4 ± 1 chunks, and effective instruction must manage intrinsic, extraneous, and germane load.',
    content:
      "Working memory capacity is sharply limited. Miller's original estimate of 7 ± 2 chunks has been refined to approximately 4 ± 1 items (Cowan, 2001) when rehearsal is prevented.\n\nThree types of cognitive load:\n1. **Intrinsic load**: Inherent complexity of the material (element interactivity)\n2. **Extraneous load**: Load imposed by poor instructional design (irrelevant information, confusing layout)\n3. **Germane load**: Load contributing to schema formation — the 'useful' kind\n\nImplication for Zettelkasten: Atomic notes (one concept per card) minimize extraneous load by presenting only one schema-relevant chunk at a time, maximizing germane load allocation.",
    tags: ['Psychology', 'Cognitive Load', 'Learning Methods'],
    category: 'psychology',
    links: [{ source: 'atomic-7', target: 'cl', type: 'unidirectional', weight: 0.72, label: 'Sub-concept' }],
  },
];
