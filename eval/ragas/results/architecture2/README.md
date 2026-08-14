# Architecture 2 evaluation results

This directory contains the curated outputs from the controlled Architecture 2
vector-versus-hybrid RAG experiment. Raw traces and runtime databases remain in
the external experiment archive.

## Run configuration

| Setting | Value |
| --- | --- |
| Source branch | `ragas-evaluation-mac-native-worker` |
| Source commit | `597fe7c` |
| Evaluation date | 2026-08-14 |
| Reviewed questions | 40 |
| Variants | `vector`, `hybrid` |
| Results per vector query | 5 |
| Maximum graph additions | 5 |
| Embedding model | `nomic-embed-text` |
| Generation model | `qwen3.5-9b-32k:latest` |
| RAGAS judge | `gemma3:4b` |

All 40 questions completed successfully in both variants, producing 80 scored
question/variant pairs.

## Retrieval and runtime averages

Times are mean seconds per question.

| Variant | ID precision | ID recall | Retrieval | Graph | Generation | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vector | 0.1833 | 0.4963 | 0.0427 | 0.0000 | 16.9694 | 17.0122 |
| Hybrid | 0.1000 | 0.5181 | 0.0460 | 0.0368 | 21.0037 | 21.0866 |

Graph expansion increased concept-ID recall by 0.0218 but reduced concept-ID
precision by 0.0833. The hybrid path was approximately 4.07 seconds slower per
question, mostly from generation rather than the 0.0368-second graph lookup.

## RAGAS averages

| Variant | Faithfulness | Factual correctness | Context precision | Context recall |
| --- | ---: | ---: | ---: | ---: |
| Vector | 0.8741 | 0.7840 | 0.8419 | 0.9917 |
| Hybrid | 0.8878 | 0.7843 | 0.7942 | 0.9792 |

In this run, graph expansion slightly improved faithfulness by 0.0137 and factual
correctness by 0.0003. It reduced context precision by 0.0478 and context recall
by 0.0125. Together with the deterministic retrieval metrics, this indicates a
small recall/faithfulness benefit at the cost of less-focused context and higher
latency. These are descriptive results from one controlled run, not statistical
significance claims.

## Included files

- `experiment_summary.json`: success counts, deterministic retrieval metrics,
  and mean stage timings.
- `ragas_summary.json`: aggregate RAGAS metrics by variant.
- `ragas_scores.csv`: row-level scores for all question/variant pairs.

The question set, evaluator, scorer, dependencies, and reproduction commands are
documented in [`../../README.md`](../../README.md).
