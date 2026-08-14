# Architecture2 RAG evaluation

This evaluation compares the same frozen Architecture2 corpus in two modes:

- `vector`: Chroma concept-note retrieval only (`use_graph=false`)
- `hybrid`: the same vector results plus one-hop Neo4j expansion

Use the shared project environment for both architectures:

```bash
conda activate ece1508
```

## 1. Prepare reviewed questions

Copy `evaluation/questions.example.jsonl` to `evaluation/questions.jsonl`. Every answer and
`reference_concept_ids` entry should be checked against the eight CH4/CH5 PDFs and the generated
concept manifests in `output/extractor/`.

## 2. Collect paired traces

Run this while Ollama and Neo4j are available and no indexing job is active:

```bash
python -m evaluation.experiment \
  --questions evaluation/questions.jsonl \
  --variants vector hybrid \
  --n-results 5 \
  --max-graph-results 5
```

The command checkpoints each question/variant record to
`output/architecture2/backend/evaluation/raw_results.jsonl`. It records the ordered context text
and IDs, separates vector from graph additions, validates model-reported `used_source_ids`, and
records latency by stage. Re-running resumes completed pairs unless `--no-resume` is supplied.

## 3. Score with Ragas

Install `backend/requirements-evaluation.txt`, preferably with a judge model that is independent
from the answer model. For a local Ollama judge:

```bash
export RAGAS_JUDGE_MODEL=gemma3:4b
python -m evaluation.score_with_ragas \
  --metrics faithfulness factual_correctness context_precision context_recall
```

Outputs are written to `output/architecture2/backend/evaluation/` as JSONL, CSV, and aggregate
JSON. The deterministic ID precision/recall in the raw experiment is the authoritative retrieval
measurement when gold concept IDs are available; Ragas provides complementary LLM-judged answer
and context metrics.

Ragas faithfulness checks the answer against generated concept notes, not directly against the
PDF. Concept-note-to-PDF faithfulness remains a separate ingestion/extraction evaluation.
