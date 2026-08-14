# Controlled RAGAS evaluation

This directory preserves the controlled Architecture 1/Architecture 2 comparison
without changing the production Architecture 2 application at the repository
root.

The reviewed question set and original RAGAS implementation came from branch
`ragas-evaluation-mac-native-worker` at commit `597fe7c`. The two commits unique
to that branch are `8d34331` and `597fe7c`. The collector in this directory has
been adapted to the current `main` interfaces so experiment-only tracing remains
inside `eval/`.

## Contents

- `questions.jsonl`: 40 reviewed CH4/CH5 questions used for the full comparison.
- `questions.example.jsonl`: two-row schema example.
- `scripts/run_experiment.py`: collects paired vector-only and hybrid traces.
- `scripts/score_with_ragas.py`: scores traces with a local Ollama judge via RAGAS.
- `results/`: curated, compact summaries copied from ignored runtime output.
- `../architecture1/`: isolated Architecture 1 reference implementation.

Source PDFs, Chroma/Neo4j databases, raw traces, model caches, and ZIP archives
must not be committed.

## Environment

Install the main backend dependencies first, then the evaluation-only packages:

```bash
python -m pip install -r backend/requirements.txt
python -m pip install -r eval/ragas/requirements.txt
```

The commands below assume the Architecture 2 corpus has already been indexed at
`output/vectorstore/chroma`, Neo4j is available for the hybrid variant, and
Ollama has the configured generation and judge models.

## Collect paired Architecture 2 traces

From the repository root:

```bash
python eval/ragas/scripts/run_experiment.py \
  --questions eval/ragas/questions.jsonl \
  --variants vector hybrid \
  --n-results 5 \
  --max-graph-results 5
```

The command checkpoints each question/variant pair and resumes by default. It
writes ignored runtime files to:

```text
output/evaluation/ragas/architecture2/raw_results.jsonl
output/evaluation/ragas/architecture2/experiment_summary.json
```

## Score with RAGAS

Use a judge model independent from the answer model when possible:

```bash
export RAGAS_JUDGE_MODEL=gemma3:4b
python eval/ragas/scripts/score_with_ragas.py \
  --metrics faithfulness factual_correctness context_precision context_recall
```

The scorer produces ignored JSONL/CSV output and `ragas_summary.json` beside the
raw trace. Deterministic concept-ID precision/recall remains the authoritative
retrieval measurement; RAGAS adds complementary LLM-judged metrics.

## Publishing results

After checking a completed run, copy only these compact artifacts into the
matching directory under `results/`:

- `experiment_summary.json`
- `ragas_summary.json`
- `ragas_scores.csv` when row-level scores are needed for analysis

Do not copy `raw_results.jsonl`, Chroma databases, source PDFs, or generated
ingestion/extraction output into Git. Record the source commit, model names,
question count, date, hardware, and command in the result directory's README.

Architecture 1 commands and its controlled retrieval baseline are documented in
`../architecture1/README.md`. Run them from `eval/architecture1/` so their Python
imports and runtime paths remain separate from Architecture 2.
