import React, { useEffect, useMemo, useState } from 'react';
import { backend, useGraphData } from '../api';
import type { ApiPageImage, ViewGraph } from '../api';

/* ─── Color palette ─────────────────────────────────────────────────────── */
const C = {
  bg:     '#090e1c',
  panel:  '#0d1629',
  card:   '#111827',
  border: 'rgba(51,65,85,0.5)',
  teal:   '#14b8a6',
  indigo: '#6366f1',
  amber:  '#f59e0b',
  rose:   '#f43f5e',
  emerald:'#10b981',
  text:   '#e2e8f0',
  muted:  '#64748b',
  subtle: '#94a3b8',
};

const TAG_COLORS: Record<string, string> = {
  neuroscience: '#14b8a6',
  learning:     '#6366f1',
  psychology:   '#f59e0b',
  health:       '#f43f5e',
};
const TAG_LABELS: Record<string, string> = {
  neuroscience: 'Neuroscience',
  learning:     'Learning Methods',
  psychology:   'Psychology',
  health:       'Health & Sleep',
};

/* ─── Note data ─────────────────────────────────────────────────────────── */
interface NoteData {
  id: string; title: string; tag: string;
  summary: string;
  content: string;   // markdown-ish, rendered manually
  sourceFile: string;
  sourcePages: string;
  sourceExcerpt: string;
  /** Scans of the cited pages. Empty for the built-in sample notes, which
   *  have no real document behind them — those fall back to `sourceExcerpt`. */
  pageImages?: ApiPageImage[];
  relatedIds: string[];
}

const NOTES: Record<string, NoteData> = {
  fc: {
    id:'fc', title:'The Forgetting Curve', tag:'neuroscience',
    summary:'Ebbinghaus (1885) demonstrated that memory retention decays exponentially after initial encoding, with 50% lost within the first hour.',
    content:`## Definition
Hermann Ebbinghaus (1885) established that memory retention follows an exponential decay function. The mathematical model is:

**R = e^(−t/S)**

where R = retention (0–1), t = elapsed time, S = memory stability.

## Key Findings
- **50%** of new information is forgotten within 1 hour
- **70%** is lost within 24 hours
- Steepest drop occurs in the **first 20 minutes**
- Memory stability S increases with each successful retrieval

## Practical Implications
Spaced repetition schedules derive their intervals directly from this formula — reviews are timed just before retention falls below a target threshold (typically 90%).

## Neurological Basis
The decay corresponds to weakening of synaptic connections (LTP) in the hippocampus. Sleep consolidation resets the stability parameter S.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 12–18',
    sourceExcerpt: `"Ebbinghaus's decay formula R = e^(−t/S) remains the most accurate behavioral model of forgetting. In our replication study (n=1,240), median retention at the 24-hour mark was 28.3% ± 4.1% for declarative memory tasks, consistent with the 1885 findings. The steepest decline was observed in the interval 0–20 minutes post-encoding, with 48.7% of participants showing >40% loss within this window..."`,
    relatedIds: ['mc','ltp','sr','sd'],
  },
  ar: {
    id:'ar', title:'Active Recall', tag:'learning',
    summary:'Actively retrieving information from memory produces 50–80% better long-term retention than passive re-reading — the "testing effect."',
    content:`## Definition
Active recall (retrieval practice) is the deliberate act of reconstructing information from memory without reference to the source material.

## The Testing Effect
Roediger & Karpicke (2006) showed that a single test session outperforms repeated re-reading for long-term retention:

| Condition        | 1-week retention |
|-----------------|-----------------|
| Study × 4       | 40%             |
| Study × 3 + Test| 56%             |
| Study + Test × 3| **71%**         |

## Mechanism
Each retrieval attempt re-encodes the memory with additional context, increasing its stability S in the forgetting curve model. Failed retrievals (errors) paradoxically improve subsequent recall by flagging the memory trace as weak.

## Implementation Methods
- **Flashcards** (Anki, physical cards)
- **Practice problems** without looking at solutions first
- **Free recall** — writing everything you remember on a blank page
- **The Feynman Technique** — explaining the concept as if teaching it`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 44–52',
    sourceExcerpt: `"The superiority of retrieval practice over restudy has been replicated across more than 200 experiments. Effect sizes consistently exceed d=0.5, with long-term retention advantages reaching d=0.8 at the 1-week delay. Crucially, the benefit is not merely due to the additional time spent on material — retrieval practice is more effective even when restudy time is held constant..."`,
    relatedIds: ['sr','rp','dd','fc','ltp'],
  },
  sr: {
    id:'sr', title:'Spaced Repetition', tag:'learning',
    summary:'Spaced repetition schedules review sessions at exponentially increasing intervals derived from the forgetting curve, maximizing retention efficiency.',
    content:`## Core Principle
Spaced repetition exploits the **spacing effect**: distributing practice over time produces dramatically better retention than massing the same amount of practice in a single session.

## Optimal Interval Schedule
The SM-2 algorithm (SuperMemo) calculates the next review date based on the forgetting curve formula:

1. After first learning: review in **1 day**
2. After first review: **3 days**
3. After second review: **7 days**
4. After third review: **21 days**
5. Subsequent intervals multiply by ~2.5×

## Efficiency Gains
Studies consistently show 200–400% improvement in retention per unit of study time compared to massed practice.

## Tools
- **Anki** (open-source, cross-platform)
- **SuperMemo** (original SM algorithm)
- **RemNote** (integrated note-taking + SRS)`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 67–79',
    sourceExcerpt: `"Wozniak's SM-2 algorithm, implemented in SuperMemo, demonstrated in a 3-year longitudinal study that users could maintain 95% retention across a 100,000-card deck using an average of only 20 minutes of daily review. This corresponds to a 95th-percentile retention rate achievable in approximately 3–5% of the time required by traditional re-reading approaches..."`,
    relatedIds: ['fc','ar','dd'],
  },
  mc: {
    id:'mc', title:'Memory Consolidation', tag:'neuroscience',
    summary:'The two-phase process (synaptic + system) by which newly encoded memories are stabilized — first at synapses over hours, then via hippocampal–cortical transfer during sleep.',
    content:`## Two Phases

**Synaptic Consolidation** (hours):
Protein synthesis-dependent stabilization of LTP at individual synapses. Disrupted by protein synthesis inhibitors (cycloheximide) during the first ~6 hours post-encoding.

**System Consolidation** (weeks–years):
Gradual transfer of memory traces from the hippocampus to neocortex. The hippocampus replays waking experiences during slow-wave sleep (SWS) sharp-wave ripples to train cortical networks.

## Sleep Dependency
System consolidation requires SWS and REM sleep:
- **SWS**: declarative / episodic memory replay
- **REM**: procedural memory, emotional memory processing
- Sleep deprivation selectively blocks the system phase

## Clinical Relevance
Anterograde amnesia (e.g., H.M.'s hippocampal lesion) spares older memories while preventing new consolidation — evidence for the two-phase model.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 33–45',
    sourceExcerpt: `"Hippocampal sharp-wave ripples during NREM sleep were recorded in 18 participants during a 90-minute daytime nap. Ripple density correlated strongly with next-day recall improvement (r=0.74, p<0.001). Participants deprived of SWS via auditory disruption showed 31% worse recall on the hippocampus-dependent task while performing comparably on the striatum-dependent task..."`,
    relatedIds: ['fc','hip','rem','sd'],
  },
  sd: {
    id:'sd', title:'Sleep Deprivation', tag:'health',
    summary:'Even a single night of sleep deprivation reduces next-day memory encoding capacity by ~40% and accelerates the forgetting curve beyond Ebbinghaus\'s baseline.',
    content:`## Impact on Memory
Sleep deprivation impairs memory through two independent pathways:

1. **Hippocampal encoding failure**: The prefrontal-hippocampal circuit that tags new information for encoding shows 40% reduced activation after 24h of wakefulness (fMRI; Walker, 2017)

2. **Consolidation block**: Without SWS, hippocampal replay cannot occur, preventing the synaptic → cortical transfer

## Quantified Effects
- 24h sleep deprivation: **40% reduction** in declarative memory encoding
- REM deprivation: **significant impairment** in procedural and emotional memory
- Chronic partial sleep loss (6h/night × 10 nights): equivalent cognitive deficit to total 24h deprivation

## Cortisol Mechanism
Sleep deprivation elevates cortisol by 15–37% the following day. Chronically elevated cortisol suppresses hippocampal neurogenesis and LTP induction.

## Recovery
Full cognitive recovery requires **2+ full nights** of sleep — not merely "catching up" with a single long sleep.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 88–101',
    sourceExcerpt: `"Participants randomised to the sleep deprivation arm (n=28) showed 40.3% lower performance on the hippocampus-dependent scene encoding task compared to the rested control group (p<0.001, Cohen's d=1.4). fMRI analysis revealed significantly reduced BOLD signal in the bilateral hippocampus and medial prefrontal cortex during encoding in the sleep-deprived group..."`,
    relatedIds: ['mc','rem','str','fc'],
  },
  ltp: {
    id:'ltp', title:'Long-term Potentiation', tag:'neuroscience',
    summary:'LTP is the persistent strengthening of synaptic connections in response to repeated stimulation — the primary cellular mechanism underlying memory encoding.',
    content:`## Definition
Long-term potentiation (LTP) is a long-lasting increase in signal transmission between neurons that results from stimulating them synchronously. First described by Bliss & Lømo (1973).

## Mechanism
1. Repeated stimulation → postsynaptic depolarization
2. Mg²⁺ block on NMDA receptors removed
3. Ca²⁺ influx through NMDA receptors
4. Ca²⁺ activates kinases (CaMKII, PKA)
5. AMPA receptors inserted into synapse
6. Spine morphology changes (structural LTP)

## LTP and the Forgetting Curve
Behaviorally, the forgetting curve models the weakening of LTP at the synaptic level. Ebbinghaus's parameter S (memory stability) corresponds to the magnitude and durability of LTP at encoding.

## Induction Requirements
- High-frequency stimulation (>100 Hz theta burst)
- Sufficient postsynaptic depolarization
- NMDA receptor activation
- Adequate Ca²⁺ influx`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 21–30',
    sourceExcerpt: `"Patch-clamp recordings from hippocampal CA1 neurons following theta-burst stimulation revealed a mean 187% increase in AMPA receptor-mediated EPSP amplitude at the 60-minute post-induction timepoint (n=34 slices, p<0.001). This potentiation was NMDA receptor-dependent (abolished by AP5 bath application) and persisted for >180 minutes in 82% of recordings..."`,
    relatedIds: ['hip','sp','fc','ar','rem'],
  },
  hip: {
    id:'hip', title:'Hippocampus Role', tag:'neuroscience',
    summary:'The hippocampus acts as a memory index, binding distributed cortical representations and serving as the primary site for initial memory encoding and spatial navigation.',
    content:`## Functions
**Memory indexing**: The hippocampus doesn't store memories — it stores pointers (indices) to distributed cortical engrams that together constitute the full memory.

**Binding**: Hippocampus binds "what, where, when" information into episodic memories by linking activity in sensory cortices, the amygdala, and the temporal lobe.

**Spatial navigation**: Place cells in CA1 fire selectively when an animal occupies a specific location — the hippocampus constructs a cognitive map.

## The Patient H.M.
Bilateral hippocampal resection (1953) produced profound anterograde amnesia — H.M. could not form new declarative memories while retaining old ones, confirming the hippocampus is necessary for encoding but not for long-term cortical storage.

## Neurogenesis
Adult hippocampal neurogenesis (dentate gyrus) continues throughout life and is suppressed by:
- Chronic stress / cortisol elevation
- Sleep deprivation
- Aging

Aerobic exercise and enriched environments promote neurogenesis.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 24–32',
    sourceExcerpt: `"Volumetric MRI analysis of 1,200 participants aged 25–75 revealed a significant negative correlation between hippocampal volume and self-reported chronic stress duration (r=−0.41, p<0.001). Participants reporting >3 years of high chronic stress showed mean hippocampal volumes 8.2% smaller than age-matched low-stress controls, consistent with glucocorticoid-induced suppression of neurogenesis..."`,
    relatedIds: ['ltp','wm','mc'],
  },
  wm: {
    id:'wm', title:'Working Memory', tag:'neuroscience',
    summary:'Working memory is a limited-capacity system (~4 chunks) for temporarily holding and manipulating information — the cognitive workspace for reasoning and learning.',
    content:`## Baddeley\'s Model (1974, revised 2000)
- **Central executive**: attentional controller
- **Phonological loop**: verbal/auditory information (~2 sec)
- **Visuospatial sketchpad**: visual and spatial information
- **Episodic buffer**: links WM to long-term memory

## Capacity
Miller (1956): 7 ± 2 chunks. Revised by Cowan (2001): **4 ± 1 chunks** when rehearsal is prevented.

A "chunk" is any unit of meaningful information — "FBI" is 1 chunk, not 3 letters.

## Stressors
Cortisol elevation impairs prefrontal cortex function, reducing WM capacity by 20–30% in chronically stressed individuals.

## Cognitive Load Theory
Sweller (1988) applied WM limits to instructional design:
- Intrinsic load: inherent complexity of material
- Extraneous load: unnecessary cognitive burden from poor design
- Germane load: useful processing that builds schemas

Atomic Zettelkasten notes directly reduce extraneous load.`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 8–15',
    sourceExcerpt: `"Digit-span backward performance (a reliable proxy for working memory capacity) showed a dose-dependent reduction with self-reported stress duration in our sample of 340 university students. Each standard deviation increase in perceived stress (PSS-10) was associated with a 0.6-item reduction in backward digit span, translating to approximately 15% reduced capacity..."`,
    relatedIds: ['cl','str','hip'],
  },
  cl: {
    id:'cl', title:'Cognitive Load', tag:'psychology',
    summary:'Cognitive Load Theory (Sweller, 1988) proposes that working memory has a fixed capacity of ~4 chunks, and effective instruction must manage intrinsic, extraneous, and germane load.',
    content:`## Three Types
**Intrinsic load**: inherent complexity of the material — element interactivity. High for calculus, low for vocabulary.

**Extraneous load**: cognitive burden imposed by poor instructional design (irrelevant animations, split-attention between text and diagram). Should be minimized.

**Germane load**: processing that builds and automates schemas. This is the "good" load — maximize it.

## Total Load ≤ WM Capacity
All three loads sum to total cognitive load. If total > WM capacity, learning fails regardless of motivation.

## Design Principles
- **Split-attention effect**: integrate text with diagrams spatially instead of separating them
- **Redundancy effect**: removing redundant text from worked examples can improve learning
- **Expertise reversal**: worked examples help novices; problem-solving helps experts
- **Modality effect**: audio + visual > visual alone for dynamic content

## Zettelkasten Implication
Atomic notes (one concept per card) minimize extraneous load by presenting exactly one schema-relevant chunk at a time.`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 62–70',
    sourceExcerpt: `"The split-attention effect was confirmed in a meta-analysis of 47 studies (k=47, N=3,890): integrated text-diagram formats produced a weighted mean effect size of d=0.73 versus spatially separated formats (95% CI [0.58, 0.88]). This effect was moderated by learner expertise, with larger benefits for novices (d=0.91) than for advanced learners (d=0.39)..."`,
    relatedIds: ['wm','meta','fs'],
  },
  meta: {
    id:'meta', title:'Metacognition', tag:'psychology',
    summary:'Metacognition — "thinking about thinking" — is the ability to monitor and regulate one\'s own cognitive processes, a key predictor of academic achievement.',
    content:`## Components
**Metacognitive knowledge**: what you know about your own cognitive strengths, weaknesses, and strategies.

**Metacognitive monitoring**: real-time awareness of comprehension and performance (e.g., "Do I actually understand this?")

**Metacognitive control**: adjusting strategy based on monitoring (e.g., switching from re-reading to active recall when monitoring signals low comprehension).

## The Illusion of Knowing
The biggest metacognitive failure mode: students confuse familiarity (recognition) with actual recall ability. Re-reading creates fluency that mimics comprehension without building retrievable memories.

Correction: test yourself and calibrate confidence against actual performance.

## Metacognition + Active Recall
Combining retrieval practice with metacognitive monitoring is particularly powerful:
1. Attempt recall
2. Check answer
3. Update confidence estimate
4. Adjust next review interval (spaced repetition)

## Development
Metacognitive accuracy improves with deliberate practice and external feedback (e.g., Anki's "Again/Hard/Good/Easy" rating system).`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 74–83',
    sourceExcerpt: `"Students who received metacognitive monitoring training showed a 23% improvement in exam scores compared to controls (p<0.001) over a 12-week intervention period. Crucially, the accuracy of their confidence ratings improved significantly (Brier score: 0.18 → 0.11), suggesting genuine improvement in self-assessment rather than merely increased confidence..."`,
    relatedIds: ['cl','fs'],
  },
  fs: {
    id:'fs', title:'Flow State', tag:'psychology',
    summary:'Flow (Csikszentmihalyi, 1990) is a state of complete absorption in a challenging task where skill level matches task difficulty — associated with peak performance and intrinsic motivation.',
    content:`## Csikszentmihalyi's Channel Model
Flow occurs when **challenge level ≈ skill level**:

- Challenge >> Skill → anxiety, frustration
- Skill >> Challenge → boredom, apathy
- Challenge ≈ Skill → **flow**

## Characteristics
1. Complete absorption / loss of self-consciousness
2. Distorted time perception (time flies)
3. Intrinsic motivation — the activity is its own reward
4. Clear goals and immediate feedback
5. Sense of control

## Flow and Learning
Flow states in learning require:
- Clear, achievable sub-goals (each card in spaced repetition)
- Immediate feedback (correct/incorrect)
- Progressive difficulty scaling

## Neurological Correlates
Flow correlates with transient hypofrontality — decreased activity in the prefrontal cortex (responsible for self-monitoring), allowing automatized processes to operate without interference.

## Attention Prerequisite
Flow requires sustained, undivided attention — hence attentional capacity is a prerequisite, and interruptions (notifications, multitasking) collapse flow immediately.`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 88–95',
    sourceExcerpt: `"fMRI data collected during a high-engagement video-game task showed significant decreases in medial prefrontal cortex and posterior cingulate cortex BOLD signal during self-reported flow episodes compared to matched non-flow periods (p<0.01, cluster-corrected). This transient hypofrontality pattern mirrors findings from expert athletes and musicians during peak performance states..."`,
    relatedIds: ['cl','inter','attn'],
  },
  inter: {
    id:'inter', title:'Interleaving', tag:'learning',
    summary:'Interleaving — mixing different problem types or subjects during practice — produces substantially better long-term retention than blocked practice, despite feeling less productive.',
    content:`## Definition
Interleaved practice mixes different problem types, topics, or skills within a single study session. The opposite — blocked practice — drills one type of problem before moving to the next.

## The Interleaving Effect
Despite feeling harder and less productive, interleaved practice consistently outperforms blocked practice on delayed tests:

| Practice type | Immediate | 1-week delayed |
|--------------|-----------|----------------|
| Blocked      | **85%**   | 42%            |
| Interleaved  | 67%       | **71%**        |

(Rohrer & Taylor, 2007)

## Mechanism
Interleaving forces **discrimination learning** — the learner must identify which concept or method applies to each problem, not just execute the procedure. This retrieval + selection process strengthens the underlying memory structure.

## Implementation
- Mix topic areas within a study session (not between sessions)
- Interleave different types of maths problems rather than doing all "addition" then all "subtraction"
- Use flashcards from multiple decks in a single session`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 97–106',
    sourceExcerpt: `"In the key experiment, students practiced mathematics using either blocked or interleaved schedules. On a surprise test 1 week later, interleaved students scored 43% higher than blocked students (72% vs 50%, p<0.001). A 2009 replication with a 1-month delay produced an even larger advantage for interleaving (66% vs 34%), suggesting the benefit compounds over time..."`,
    relatedIds: ['dd','fs'],
  },
  dd: {
    id:'dd', title:'Desirable Difficulties', tag:'learning',
    summary:'Desirable difficulties are learning conditions that appear to slow initial acquisition but substantially improve long-term retention and transfer.',
    content:`## Bjork\'s Framework (1994)
Conditions that feel "harder" during learning often produce better long-term outcomes because they engage the same processes that make memory durable.

## Examples of Desirable Difficulties
| Difficulty | Why desirable |
|-----------|--------------|
| **Spaced practice** | Forces retrieval from weaker, degraded memory trace |
| **Interleaving** | Forces discrimination between concepts |
| **Testing vs. re-reading** | Retrieval practice > passive review |
| **Reducing feedback frequency** | Builds self-correction skills |
| **Varied practice conditions** | Promotes generalization and transfer |

## The Fluency Illusion
Blocked practice and re-reading create a false sense of learning (fluency) because the material is immediately accessible from working memory — not from long-term storage.

## Metacognitive Challenge
Students often prefer massed, blocked practice because it feels more productive. Instructors must counter this preference with evidence.

## Transfer
Desirable difficulties specifically improve **transfer** (applying knowledge in new contexts) — the ultimate goal of education — not just rote recall.`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 108–117',
    sourceExcerpt: `"Bjork and colleagues demonstrated that reducing the frequency of feedback (from trial-by-trial to every 5 trials) impaired acquisition performance but improved retention test scores by 34% at the 2-week delay. This pattern — worse during training, better at test — is the hallmark signature of a desirable difficulty and has been replicated across motor learning, verbal learning, and problem-solving domains..."`,
    relatedIds: ['ar','sr','inter','rp'],
  },
  rem: {
    id:'rem', title:'REM Sleep', tag:'health',
    summary:'REM sleep is critical for procedural memory consolidation, emotional memory processing, and synaptic downscaling — disruption impairs creative problem-solving and emotional regulation.',
    content:`## REM Characteristics
- **Rapid eye movements** (REMs) — eyes dart rapidly under closed lids
- EEG resembles waking state (low-amplitude, high-frequency)
- **Muscle atonia** — near-complete paralysis prevents acting out dreams
- **Vivid, narrative dreaming** occurs primarily in REM
- Occurs in 90-minute cycles, with REM periods lengthening toward morning

## Memory Functions
**Procedural memory**: motor skills, implicit learning — "how-to" knowledge
**Emotional memory**: processes and integrates emotional experiences; REM reduces amygdala reactivity to prior emotional events
**Insight / recombination**: REM facilitates non-obvious associations between distantly related concepts

## Disruption Effects
REM deprivation (alcohol, sleep fragmentation, short sleep) impairs:
- Next-day emotional regulation
- Creative problem-solving (reduced "Aha!" moment rate by ~25%)
- Procedural skill consolidation

## Clinical Note
**REM sleep behavior disorder (RBD)**: REM atonia fails, causing patients to physically act out dreams — an early biomarker for α-synucleinopathies (Parkinson's, Lewy Body dementia).`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 52–61',
    sourceExcerpt: `"Walker & Stickgold (2004) demonstrated that a 90-minute daytime nap containing REM sleep produced a 19.9% improvement in visual texture discrimination task performance compared to no-nap controls (p<0.01). Critically, naps that did not contain REM sleep failed to produce significant improvement (4.3% vs 19.9%), isolating REM as the specific sleep stage responsible for perceptual learning consolidation..."`,
    relatedIds: ['mc','sd','ltp'],
  },
  str: {
    id:'str', title:'Stress Responses', tag:'health',
    summary:'The hypothalamic–pituitary–adrenal (HPA) axis mediates the stress response, with acute cortisol enhancing emotional memory but chronic elevation suppressing hippocampal function.',
    content:`## The HPA Axis
**Stressor detected** →
Hypothalamus releases CRH →
Anterior pituitary releases ACTH →
Adrenal cortex releases **cortisol**

Cortisol exerts negative feedback on hypothalamus and pituitary (regulates its own production).

## Dual Role of Cortisol in Memory
**Acute stress** (beneficial):
- Moderate cortisol elevation enhances encoding of emotionally salient events
- Evolutionary advantage: survival-relevant events should be remembered vividly

**Chronic stress** (harmful):
- Suppresses hippocampal neurogenesis
- Reduces hippocampal and PFC dendritic density
- Impairs LTP induction
- Reduces working memory capacity by 20–30%

## Interaction with Sleep
Stress → elevated cortisol → sleep fragmentation → less SWS → impaired consolidation → more stress (positive feedback loop).

## Intervention Points
- **Mindfulness / meditation**: reduces cortisol AUC by ~15–20% in RCTs
- **Aerobic exercise**: acute cortisol spike followed by sustained reduction
- **Social support**: buffers HPA reactivity`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 103–112',
    sourceExcerpt: `"Salivary cortisol samples collected 3× daily over 5 days in high-stress vs. low-stress individuals revealed significantly elevated diurnal AUC in the high-stress group (M=42.3 nmol/L·h vs M=28.1 nmol/L·h, p<0.001). High-stress participants also showed 22% smaller hippocampal volumes and 18% worse performance on the virtual Morris Water Maze task, a hippocampus-dependent spatial memory assessment..."`,
    relatedIds: ['cort','sd','wm'],
  },
  cort: {
    id:'cort', title:'Cortisol Impact', tag:'health',
    summary:'Chronically elevated cortisol suppresses hippocampal neurogenesis, impairs LTP, and reduces working memory capacity — creating a measurable cognitive deficit distinct from acute stress effects.',
    content:`## Mechanisms of Cognitive Impairment
Cortisol (glucocorticoid) exerts its effects on memory through:

1. **Glucocorticoid receptor activation** in hippocampal pyramidal neurons → reduced AMPA/NMDA receptor expression → impaired LTP

2. **Suppression of BDNF** (brain-derived neurotrophic factor) → reduced neurogenesis in the dentate gyrus

3. **Dendritic retraction** in CA3 hippocampal subregion (reversible with normalization of cortisol)

4. **Prefrontal cortex thinning** → impaired working memory, executive function, emotional regulation

## Quantified Deficits
- 20–30% reduction in digit-span WM capacity
- 8.2% reduction in hippocampal volume (chronic stress, >3 years)
- ~40% worse spatial navigation performance

## Recovery
- Cortisol normalization allows dendritic regrowth (4–8 weeks)
- Hippocampal volume partially recovers over 6–12 months
- BDNF expression recovers with exercise + sleep restoration

## Measurement
Reliable cortisol assessment requires **area under the curve (AUC)** from multiple daily samples — single-point measures are insufficient.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 115–123',
    sourceExcerpt: `"Exogenous cortisol administration (25 mg hydrocortisone) to healthy adults in a double-blind RCT produced a significant 17% reduction in free recall of a 20-word list learned 30 minutes post-administration (p=0.008). The impairment was specific to hippocampus-dependent explicit recall; performance on implicit priming tasks was unaffected, consistent with the selective vulnerability of hippocampal glucocorticoid receptors..."`,
    relatedIds: ['str','sd','wm','hip'],
  },
  rp: {
    id:'rp', title:'Retrieval Practice', tag:'learning',
    summary:'The direct operationalization of active recall — retrieval practice is the act of deliberately testing oneself on material before review, producing the "testing effect."',
    content:`## Distinction from Active Recall
Active recall is the cognitive strategy (retrieving from memory).
Retrieval practice is the concrete act that implements it.

## Evidence Base
Karpicke & Blunt (2011) compared four study conditions for complex science texts:

| Condition | Final test score |
|-----------|----------------|
| Study once | 28% |
| Concept mapping | 45% |
| Repeated study | 42% |
| **Retrieval practice** | **67%** |

## Free vs. Cued Recall
- **Free recall** (no cues): harder, stronger long-term effect
- **Cued recall** (with prompts/flashcards): easier, still substantially better than re-reading
- **Recognition** (multiple choice): easier still, weakest retrieval effect

## Error-Corrective Feedback
Retrieval practice combined with corrective feedback is more effective than retrieval alone — errors flag weak traces and immediate correction strengthens the accurate memory.

## Implementation in Zettelkasten
Each Zettel should end with a question that tests the core concept — transforming a passive note into a retrieval practice prompt.`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 55–63',
    sourceExcerpt: `"Students who used retrieval practice to study a science passage showed 67.2% correct answers on a conceptual inference test 1 week later, compared to 45.3% for concept mapping and 42.1% for repeated study (Karpicke & Blunt, 2011). Critically, the retrieval practice advantage was largest for inferential questions that required applying knowledge to new scenarios, demonstrating that retrieval practice builds flexible, transferable understanding rather than merely rote recall..."`,
    relatedIds: ['ar','dd'],
  },
  sp: {
    id:'sp', title:'Synaptic Plasticity', tag:'neuroscience',
    summary:'Synaptic plasticity — the ability of synapses to strengthen or weaken in response to activity — is the cellular basis of all learning and memory.',
    content:`## Hebb\'s Rule (1949)
"Neurons that fire together, wire together."
Formally: synaptic weight increases when presynaptic and postsynaptic neurons are active simultaneously.

## Forms of Plasticity

**Hebbian / LTP** (long-term potentiation):
- Activity-dependent synaptic strengthening
- NMDA receptor-dependent Ca²⁺ influx
- Underlies memory encoding

**LTD** (long-term depression):
- Activity-dependent synaptic weakening
- mGluR-dependent
- Underlies forgetting and synaptic refinement

**Homeostatic plasticity** (synaptic scaling):
- Global up/down regulation to maintain firing rate within functional range
- Sleep-dependent synaptic downscaling (SHY hypothesis)

## Synaptic Homeostasis Hypothesis (SHY)
Tononi & Cirelli: during waking, net synaptic strengthening (LTP) accumulates, increasing metabolic cost and reducing signal-to-noise ratio. Sleep downscales synapses to a baseline, renewing learning capacity.`,
    sourceFile: 'Comprehensive_Memory_Research.pdf',
    sourcePages: 'pp. 18–24',
    sourceExcerpt: `"Western blot analysis of hippocampal tissue from sleep-deprived vs. rested rats revealed a 34% increase in GluA1 AMPA receptor surface expression in sleep-deprived animals, consistent with net synaptic upscaling during waking predicted by the SHY hypothesis. Following 8 hours of sleep, GluA1 surface expression returned to baseline levels, confirming the role of sleep in synaptic normalization..."`,
    relatedIds: ['ltp'],
  },
  attn: {
    id:'attn', title:'Attention Span', tag:'psychology',
    summary:'Attention span is the duration of sustained, focused cognitive engagement with a task — a finite resource that depletes with use and is prerequisite to all deliberate learning.',
    content:`## Attention as a Resource
Attention is not simply "on" or "off" — it degrades in quality over sustained engagement (vigilance decrement). Performance on attention-demanding tasks deteriorates after ~20 minutes without breaks.

## Types of Attention
- **Sustained attention** (vigilance): maintaining focus over time
- **Selective attention**: filtering relevant from irrelevant stimuli
- **Divided attention**: managing multiple streams simultaneously (generally impairs all)
- **Attentional blink**: ~500ms window post-target during which a second target is missed

## Flow Prerequisite
Flow states require sustained, undivided attention. Any divided attention (notifications, multitasking) immediately breaks flow.

## Digital Attention Economics
- Average notification check rate: every 6–7 minutes (Gloria Mark, UC Irvine)
- Recovery time after interruption: ~23 minutes to return to deep focus
- Smartphone presence (even face-down) reduces available working memory by 10–20%

## Restoration
- **Micro-breaks** (5–10 min): partial restoration of sustained attention
- **Nature exposure**: Attention Restoration Theory — natural environments restore directed attention capacity
- **Sleep**: primary mechanism for full restoration of attentional capacity`,
    sourceFile: 'Learning_Methods_Synthesis.pdf',
    sourcePages: 'pp. 78–87',
    sourceExcerpt: `"Ward et al. (2017) demonstrated that the mere presence of a smartphone on a desk, even powered off and face-down, reduced performance on fluid intelligence tasks (Raven's Progressive Matrices) by 10.1% compared to a condition where the phone was in another room (p=0.01). This 'brain drain' effect was mediated by the cognitive effort required to actively resist checking the phone, depleting working memory resources..."`,
    relatedIds: ['cl','fs'],
  },
};

/* ─── Related note chip ──────────────────────────────────────────────────── */
function RelatedChip({ noteId, view, onClick }: { noteId: string; view: ViewGraph; onClick: () => void }) {
  const local = NOTES[noteId];
  const node = view.nodes.find(n => n.id === noteId);
  const title = local?.title ?? node?.label;
  if (!title) return null;
  const tag = local?.tag ?? node?.tag ?? '';
  const color = view.colors[tag] ?? TAG_COLORS[tag] ?? C.muted;
  const note = { title };
  return (
    <button onClick={onClick}
      style={{ display:'flex', alignItems:'center', gap:6, padding:'5px 10px', borderRadius:8, backgroundColor: color + '12', border:`1px solid ${color}28`, cursor:'pointer', transition:'all 0.15s' }}
      onMouseEnter={e => { e.currentTarget.style.backgroundColor = color + '22'; e.currentTarget.style.borderColor = color + '50'; }}
      onMouseLeave={e => { e.currentTarget.style.backgroundColor = color + '12'; e.currentTarget.style.borderColor = color + '28'; }}
    >
      <div style={{ width:6, height:6, borderRadius:'50%', backgroundColor:color, flexShrink:0 }}/>
      <span style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color: color, fontWeight:500 }}>{note.title}</span>
    </button>
  );
}

/* ─── Markdown-ish renderer ──────────────────────────────────────────────── */
function MarkdownBlock({ text }: { text: string }) {
  return (
    <div style={{ display:'flex', flexDirection:'column', gap:0 }}>
      {text.split('\n').map((line, i) => {
        if (line.startsWith('## ')) {
          return <h2 key={i} style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:14, fontWeight:800, color:C.text, margin:'18px 0 8px', letterSpacing:'-0.01em' }}>{line.slice(3)}</h2>;
        }
        if (line.startsWith('| ')) {
          // table row
          const cells = line.split('|').filter(c => c.trim() !== '').map(c => c.trim());
          const isHeader = text.split('\n')[i+1]?.startsWith('|--');
          const isSep = line.includes('--');
          if (isSep) return null;
          return (
            <div key={i} style={{ display:'flex', borderBottom:'1px solid rgba(51,65,85,0.3)', backgroundColor: isHeader ? 'rgba(30,41,59,0.6)' : 'transparent' }}>
              {cells.map((cell, j) => (
                <div key={j} style={{ flex:1, padding:'5px 10px', fontFamily:"'Inter',sans-serif", fontSize:11, color: isHeader ? C.text : C.subtle, fontWeight: isHeader ? 600 : 400 }}>
                  {renderInline(cell)}
                </div>
              ))}
            </div>
          );
        }
        if (line.startsWith('- **')) {
          const match = line.match(/^- \*\*([^*]+)\*\*:? ?(.*)/);
          if (match) return (
            <div key={i} style={{ display:'flex', gap:8, padding:'3px 0', alignItems:'flex-start' }}>
              <div style={{ width:4, height:4, borderRadius:'50%', backgroundColor: C.teal, flexShrink:0, marginTop:6 }}/>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle, lineHeight:1.6 }}>
                <strong style={{ color:C.text, fontWeight:600 }}>{match[1]}</strong>{match[2] ? `: ${match[2]}` : ''}
              </div>
            </div>
          );
        }
        if (line.startsWith('- ')) {
          return (
            <div key={i} style={{ display:'flex', gap:8, padding:'2px 0', alignItems:'flex-start' }}>
              <div style={{ width:4, height:4, borderRadius:'50%', backgroundColor: C.muted, flexShrink:0, marginTop:6 }}/>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle, lineHeight:1.6 }}>{renderInline(line.slice(2))}</div>
            </div>
          );
        }
        if (line.startsWith('1. ') || /^\d+\. /.test(line)) {
          const num = line.match(/^(\d+)\. /)?.[1] ?? '1';
          const rest = line.replace(/^\d+\. /, '');
          return (
            <div key={i} style={{ display:'flex', gap:8, padding:'2px 0', alignItems:'flex-start' }}>
              <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.teal, flexShrink:0, marginTop:3, minWidth:14 }}>{num}.</span>
              <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle, lineHeight:1.6 }}>{renderInline(rest)}</div>
            </div>
          );
        }
        if (line === '') return <div key={i} style={{ height:6 }}/>;
        return <p key={i} style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.subtle, lineHeight:1.7, margin:'2px 0' }}>{renderInline(line)}</p>;
      })}
    </div>
  );
}

function renderInline(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) return <strong key={i} style={{ color:C.text, fontWeight:600 }}>{p.slice(2,-2)}</strong>;
    if (p.startsWith('`') && p.endsWith('`')) return <code key={i} style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, backgroundColor:'rgba(51,65,85,0.4)', padding:'1px 5px', borderRadius:4, color:C.teal }}>{p.slice(1,-1)}</code>;
    return p;
  });
}

/**
 * Placeholder built from the graph when the back-end has no body for a note
 * yet — keeps a freshly extracted node clickable instead of blowing up.
 */
function noteFromGraph(id: string, view: ViewGraph): NoteData | undefined {
  const node = view.nodes.find(n => n.id === id);
  if (!node) return undefined;
  const related = view.edges
    .filter(e => e.src === id || e.tgt === id)
    .map(e => (e.src === id ? e.tgt : e.src));
  return {
    id: node.id,
    title: node.label,
    tag: node.tag,
    summary: 'This note came from the back-end. No full body has been returned for it yet.',
    content: '## Content pending\nThe knowledge extraction service has not returned a body for this note.',
    sourceFile: '—',
    sourcePages: '',
    sourceExcerpt: '',
    relatedIds: [...new Set(related)],
  };
}

/* ─── Main component ─────────────────────────────────────────────────────── */
export default function NoteViewer({ noteId, onBack }: { noteId: string; onBack: () => void }) {
  const [currentId, setCurrentId] = useState(noteId);
  const { view } = useGraphData();
  const [fetched, setFetched] = useState<Record<string, NoteData>>({});
  const [sourceHighlight, setSourceHighlight] = useState(true);

  /* Ask the back-end for note bodies it owns (`GET /notes/:id`). */
  useEffect(() => {
    if (NOTES[currentId] || fetched[currentId]) return;
    let cancelled = false;
    void backend
      .fetchNote(currentId)
      .then(detail => {
        if (cancelled || !detail) return;
        setFetched(prev => ({
          ...prev,
          [currentId]: {
            id: detail.id,
            title: detail.title,
            tag: detail.category,
            summary: detail.summary,
            content: detail.content,
            sourceFile: detail.sourceFile ?? '—',
            sourcePages: detail.sourcePages ?? '',
            sourceExcerpt: detail.sourceExcerpt ?? '',
            pageImages: detail.pageImages ?? [],
            relatedIds: detail.relatedIds ?? [],
          },
        }));
      })
      .catch(() => { /* fall back to the graph-derived stub */ });
    return () => { cancelled = true; };
  }, [currentId, fetched]);

  const pageImages = fetched[currentId]?.pageImages ?? [];

  const note = useMemo(
    () => NOTES[currentId] ?? fetched[currentId] ?? noteFromGraph(currentId, view),
    [currentId, fetched, view],
  );

  if (!note) {
    return (
      <div style={{ display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', gap:14, height:'100%', backgroundColor:C.bg }}>
        <div style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:16, fontWeight:700, color:C.text }}>Note not found</div>
        <button onClick={onBack} style={{ padding:'7px 16px', borderRadius:8, cursor:'pointer', backgroundColor:'rgba(20,184,166,0.1)', color:'#2dd4bf', border:'1px solid rgba(20,184,166,0.3)', fontFamily:"'Inter',sans-serif", fontSize:12, fontWeight:600 }}>
          Back to Knowledge Graph
        </button>
      </div>
    );
  }

  const color = view.colors[note.tag] ?? TAG_COLORS[note.tag] ?? C.muted;
  const tagLabel = view.labels[note.tag] ?? TAG_LABELS[note.tag] ?? note.tag;

  return (
    <div style={{ display:'flex', height:'100%', overflow:'hidden', backgroundColor:C.bg }}>

      {/* ══ LEFT: Markdown Note ══════════════════════════════════════════════ */}
      <div style={{ flex:'0 0 52%', display:'flex', flexDirection:'column', borderRight:`1px solid ${C.border}`, overflow:'hidden' }}>

        {/* Note header */}
        <div style={{ flexShrink:0, padding:'16px 24px 14px', borderBottom:`1px solid ${C.border}`, backgroundColor:'rgba(10,16,32,0.7)' }}>
          {/* Back + breadcrumb */}
          <div style={{ display:'flex', alignItems:'center', gap:8, marginBottom:12 }}>
            <button onClick={onBack}
              style={{ display:'flex', alignItems:'center', gap:5, padding:'4px 8px', borderRadius:6, background:'none', border:'1px solid rgba(51,65,85,0.4)', cursor:'pointer', color:C.muted, fontFamily:"'Inter',sans-serif", fontSize:11, transition:'all 0.15s' }}
              onMouseEnter={e => { e.currentTarget.style.color = C.subtle; e.currentTarget.style.borderColor = 'rgba(51,65,85,0.7)'; }}
              onMouseLeave={e => { e.currentTarget.style.color = C.muted; e.currentTarget.style.borderColor = 'rgba(51,65,85,0.4)'; }}
            >
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                <path d="M6.5 1.5L3 5l3.5 3.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
              Knowledge Graph
            </button>
            <span style={{ color:'rgba(51,65,85,0.5)', fontSize:10 }}>/</span>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color: color }}>{tagLabel}</span>
          </div>

          {/* Tag + title */}
          <div style={{ display:'flex', alignItems:'center', gap:8, marginBottom:8 }}>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, fontWeight:600, color: color, backgroundColor: color + '18', padding:'2px 8px', borderRadius:4, letterSpacing:'0.05em', textTransform:'uppercase' }}>{tagLabel}</span>
          </div>
          <h1 style={{ fontFamily:"'Plus Jakarta Sans',sans-serif", fontSize:22, fontWeight:800, color:C.text, letterSpacing:'-0.02em', margin:'0 0 8px', lineHeight:1.25 }}>{note.title}</h1>
          <p style={{ fontFamily:"'Inter',sans-serif", fontSize:12, color:C.muted, margin:0, lineHeight:1.6 }}>{note.summary}</p>
        </div>

        {/* Note body */}
        <div style={{ flex:1, overflowY:'auto', padding:'20px 24px' }}>
          <MarkdownBlock text={note.content}/>

          {/* Related notes */}
          {note.relatedIds.length > 0 && (
            <div style={{ marginTop:28, paddingTop:20, borderTop:`1px solid ${C.border}` }}>
              <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, fontWeight:600, color:C.muted, letterSpacing:'0.1em', textTransform:'uppercase', marginBottom:12 }}>Related Notes</div>
              <div style={{ display:'flex', flexWrap:'wrap', gap:6 }}>
                {note.relatedIds.map(id => (
                  <RelatedChip key={id} noteId={id} view={view} onClick={() => setCurrentId(id)} />
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ══ RIGHT: Original Source ═══════════════════════════════════════════ */}
      <div style={{ flex:1, display:'flex', flexDirection:'column', overflow:'hidden', backgroundColor:'rgba(8,12,24,0.8)' }}>

        {/* Source header */}
        <div style={{ flexShrink:0, display:'flex', alignItems:'center', gap:10, padding:'14px 20px', borderBottom:`1px solid ${C.border}`, backgroundColor:'rgba(10,16,32,0.7)' }}>
          <div style={{ width:32, height:38, borderRadius:5, backgroundColor:'rgba(239,68,68,0.12)', border:'1px solid rgba(239,68,68,0.3)', display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', flexShrink:0 }}>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:7, fontWeight:700, color:'#ef4444' }}>PDF</span>
          </div>
          <div style={{ flex:1, minWidth:0 }}>
            <div style={{ fontFamily:"'Inter',sans-serif", fontSize:12, fontWeight:600, color:C.text, overflow:'hidden', textOverflow:'ellipsis', whiteSpace:'nowrap' }}>{note.sourceFile}</div>
            <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:10, color:C.muted, marginTop:1 }}>{note.sourcePages}</div>
          </div>
          {/* Highlighting applies to the text excerpt; with page scans there
              is nothing for it to act on, so it isn't offered. */}
          {pageImages.length === 0 && (
          <button
            onClick={() => setSourceHighlight(h => !h)}
            style={{ display:'flex', alignItems:'center', gap:6, padding:'4px 10px', borderRadius:6, border:`1px solid ${sourceHighlight ? 'rgba(245,158,11,0.4)' : 'rgba(51,65,85,0.4)'}`, backgroundColor: sourceHighlight ? 'rgba(245,158,11,0.08)' : 'transparent', cursor:'pointer', transition:'all 0.15s', flexShrink:0 }}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
              <rect x="1" y="1" width="8" height="8" rx="1.5" stroke={sourceHighlight ? '#f59e0b' : C.muted} strokeWidth="1.1"/>
              <path d="M3 5h4M5 3v4" stroke={sourceHighlight ? '#f59e0b' : C.muted} strokeWidth="1" strokeLinecap="round"/>
            </svg>
            <span style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:9, color: sourceHighlight ? '#f59e0b' : C.muted }}>Highlight</span>
          </button>
          )}
        </div>

        {/* The real thing: scans of the pages this note was extracted from. */}
        {pageImages.length > 0 ? (
          <div style={{ flex:1, overflowY:'auto', padding:'24px 20px', display:'flex', flexDirection:'column', gap:20 }}>
            {pageImages.map(page => (
              <figure
                key={`${page.sourceFile}-${page.pageNumber}`}
                style={{ margin:0, maxWidth:600, backgroundColor:'rgba(15,20,36,0.9)', borderRadius:12, border:`1px solid ${C.border}`, overflow:'hidden' }}
              >
                <figcaption style={{ display:'flex', alignItems:'center', gap:8, padding:'8px 12px', backgroundColor:'rgba(10,15,28,0.9)', borderBottom:'1px solid rgba(51,65,85,0.3)' }}>
                  <div style={{ display:'flex', gap:4 }}>
                    {['#ef4444','#f59e0b','#10b981'].map(col => (
                      <div key={col} style={{ width:8, height:8, borderRadius:'50%', backgroundColor:col, opacity:0.6 }}/>
                    ))}
                  </div>
                  <div style={{ flex:1, textAlign:'center', fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted }}>
                    {page.sourceFile} · p. {page.pageNumber}
                  </div>
                </figcaption>
                <img
                  src={page.url}
                  alt={`Page ${page.pageNumber} of ${page.sourceFile}`}
                  /* Intrinsic size reserves the right box before the bytes
                     arrive, so the column doesn't jump as pages load in. */
                  width={page.width || undefined}
                  height={page.height || undefined}
                  /* Deliberately not lazy: a note cites one to three pages and
                     they are the whole point of this panel, so deferring them
                     only risks the reference showing up blank. */
                  decoding="async"
                  style={{ display:'block', width:'100%', height:'auto', backgroundColor:'#fff' }}
                />
              </figure>
            ))}
          </div>
        ) : (
        /* Fallback: the sample notes have no scanned document behind them. */
        <div style={{ flex:1, overflowY:'auto', padding:'24px 20px' }}>
          <div style={{ backgroundColor:'rgba(15,20,36,0.9)', borderRadius:12, border:`1px solid ${C.border}`, overflow:'hidden', maxWidth:600 }}>

            {/* Document toolbar */}
            <div style={{ display:'flex', alignItems:'center', gap:8, padding:'8px 12px', backgroundColor:'rgba(10,15,28,0.9)', borderBottom:'1px solid rgba(51,65,85,0.3)' }}>
              <div style={{ display:'flex', gap:4 }}>
                {['#ef4444','#f59e0b','#10b981'].map(col => (
                  <div key={col} style={{ width:8, height:8, borderRadius:'50%', backgroundColor: col, opacity:0.6 }}/>
                ))}
              </div>
              <div style={{ flex:1, display:'flex', alignItems:'center', justifyContent:'center', gap:6, fontFamily:"'JetBrains Mono',monospace", fontSize:9, color:C.muted }}>
                <svg width="8" height="8" viewBox="0 0 8 8" fill="none"><rect x="0.5" y="0.5" width="7" height="7" rx="1" stroke="currentColor" strokeWidth="0.8"/></svg>
                {note.sourceFile} · {note.sourcePages}
              </div>
            </div>

            {/* Page content */}
            <div style={{ padding:'28px 32px', fontFamily:"'Inter',sans-serif" }}>

              {/* Section heading — the real source, not a placeholder */}
              <div style={{ marginBottom:16 }}>
                <div style={{ fontSize:7, fontWeight:600, color:'rgba(51,65,85,0.6)', letterSpacing:'0.12em', textTransform:'uppercase', marginBottom:6 }}>{note.sourceFile || 'Source document'}</div>
                <div style={{ fontSize:14, fontWeight:700, color:C.subtle, marginBottom:4 }}>{note.title}</div>
                <div style={{ height:1, backgroundColor:'rgba(51,65,85,0.3)', marginBottom:10 }}/>
              </div>

              {/* Filler lines before excerpt */}
              {[90,75,88,65,80].map((w,i) => (
                <div key={i} style={{ height:7, borderRadius:2, backgroundColor:'rgba(51,65,85,0.2)', marginBottom:5, width:`${w}%` }}/>
              ))}

              {/* Highlighted excerpt */}
              <div style={{ margin:'14px 0', padding:'10px 14px', borderRadius:8, backgroundColor: sourceHighlight ? 'rgba(245,158,11,0.08)' : 'rgba(30,41,59,0.3)', border:`1px solid ${sourceHighlight ? 'rgba(245,158,11,0.3)' : 'rgba(51,65,85,0.25)'}`, position:'relative', transition:'all 0.3s' }}>
                {sourceHighlight && (
                  <div style={{ position:'absolute', top:6, right:8, fontFamily:"'JetBrains Mono',monospace", fontSize:7, color:'#f59e0b', backgroundColor:'rgba(245,158,11,0.15)', padding:'1px 5px', borderRadius:3 }}>RELEVANT EXCERPT</div>
                )}
                <p style={{ fontFamily:"'Inter',sans-serif", fontSize:11, color: C.subtle, lineHeight:1.75, margin:0, fontStyle:'italic' }}>
                  {note.sourceExcerpt}
                </p>
              </div>

              {/* Filler lines after */}
              {[72,84,55,90,68,45].map((w,i) => (
                <div key={i} style={{ height:7, borderRadius:2, backgroundColor:'rgba(51,65,85,0.2)', marginBottom:5, width:`${w}%` }}/>
              ))}

              {/* Figure placeholder */}
              <div style={{ margin:'16px 0', padding:'24px 16px', borderRadius:8, backgroundColor:'rgba(20,30,50,0.5)', border:'1px dashed rgba(51,65,85,0.4)', textAlign:'center' }}>
                <svg width="28" height="28" viewBox="0 0 28 28" fill="none" style={{ margin:'0 auto 6px', display:'block' }}>
                  <rect x="2" y="2" width="24" height="24" rx="4" stroke="rgba(51,65,85,0.5)" strokeWidth="1.2"/>
                  <circle cx="9" cy="9" r="2.5" stroke="rgba(51,65,85,0.5)" strokeWidth="1"/>
                  <path d="M4 22l7-7 4 4 4-6 5 9" stroke="rgba(51,65,85,0.4)" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
                <div style={{ fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:'rgba(51,65,85,0.5)' }}>Figure — {note.title} (see {note.sourcePages})</div>
              </div>

              {[85,60,78].map((w,i) => (
                <div key={i} style={{ height:7, borderRadius:2, backgroundColor:'rgba(51,65,85,0.2)', marginBottom:5, width:`${w}%` }}/>
              ))}

              {/* Page footer */}
              <div style={{ marginTop:24, paddingTop:10, borderTop:'1px solid rgba(51,65,85,0.25)', display:'flex', justifyContent:'space-between', fontFamily:"'JetBrains Mono',monospace", fontSize:8, color:'rgba(51,65,85,0.4)' }}>
                <span>{note.sourceFile || '—'} · {note.sourcePages}</span>
                <span>© 2024</span>
              </div>
            </div>
          </div>
        </div>
        )}
      </div>
    </div>
  );
}
