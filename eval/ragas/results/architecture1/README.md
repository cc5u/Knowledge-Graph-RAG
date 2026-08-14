# Architecture 1 evaluation results

This directory contains the curated outputs from the controlled Architecture 1
vector-versus-hybrid RAG experiment. Raw traces and runtime databases remain in
the external experiment archive.

## Run configuration

| Setting | Value |
| --- | --- |
| Source branch | `architecture1-controlled-eval` |
| Source commit | `740850d` |
| Evaluation date | 2026-08-13 |
| Reviewed questions | 40 |
| Variants | `vector`, `hybrid` |
| Results per vector query | 5 |
| Maximum graph additions | 5 |
| Embedding model | `nomic-embed-text:latest` |
| Generation model | `qwen3.5-9b-32k:latest` |
| RAGAS judge | `gemma3:4b` |

All 40 questions completed successfully in both variants, producing 80 scored
question/variant pairs.

## Runtime averages

Times are mean seconds per question.

| Variant | Retrieval | Generation | Total |
| --- | ---: | ---: | ---: |
| Vector | 0.0647 | 81.3483 | 81.4130 |
| Hybrid | 0.0938 | 74.5980 | 74.6917 |

Architecture 1 did not record graph expansion as a separate timing field, so it
is included in the hybrid retrieval/total path.

## RAGAS averages

| Variant | Faithfulness | Factual correctness | Context precision | Context recall |
| --- | ---: | ---: | ---: | ---: |
| Vector | 0.8920 | 0.8080 | 0.8372 | 1.0000 |
| Hybrid | 0.9341 | 0.8455 | 0.7990 | 0.9917 |

In this run, graph expansion improved faithfulness by 0.0421 and factual
correctness by 0.0375. It reduced context precision by 0.0382 and context recall
by 0.0083, suggesting that the extra graph context helped answer generation but
also introduced some less-focused evidence. These are descriptive results from
one controlled run, not statistical significance claims.

## Included files

- `experiment_summary.json`: success counts and mean stage timings.
- `ragas_summary.json`: aggregate RAGAS metrics by variant.
- `ragas_scores.csv`: row-level scores for all question/variant pairs.

The original commands and Architecture 1 implementation are documented in
[`../../../architecture1/README.md`](../../../architecture1/README.md).
