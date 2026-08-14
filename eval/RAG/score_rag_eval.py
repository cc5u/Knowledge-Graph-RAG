"""Scores eval/RAG/rag_eval_raw.json (produced by run_rag_eval.py) against question.csv's gold
columns: retrieval hit-rate/MRR, answer-quality (token-F1 + embedding cosine similarity),
LLM-judged faithfulness + context precision, and a timing summary if trace data was captured.

Runs on the host — Ollama itself runs on the host machine (see RAG_HOST in
backend/compose.yaml: containers reach it via host.docker.internal), so embedding and chat
calls don't need docker exec. No other project import dependency.

Requires: ollama (not part of backend/requirements*.txt — this is a host-side analysis tool).
    pip install ollama

Usage:
    python eval/RAG/score_rag_eval.py [--raw PATH] [--out PATH] [--judge-model MODEL] [--no-llm-judge]

Retrieval hit = gold Source Doc ID appears among a question's citation source_doc_ids (doc-ID
match only — citation page granularity may not line up cleanly with question.csv's page
ranges). MRR uses citation order (already ranked by retrieval, then graph-expansion appended).

Token-F1 is the SQuAD-style lexical overlap metric (precision/recall/F1 over token multiset
overlap after lowercasing/stripping punctuation) — a stdlib-only lexical cross-check alongside
the semantic embedding-cosine-similarity score.

Faithfulness and context precision are LLM-judged (adds ~2 extra model calls per question, so
noticeably slower — pass --no-llm-judge to skip them for a fast rerun of the cheap metrics):
- Faithfulness: the judge decomposes the generated answer into atomic claims and marks each as
  supported by the retrieved context or not; faithfulness = supported / total claims (an answer
  with zero claims, e.g. "I don't know", is trivially faithful = 1.0 — it asserts nothing
  unsupported, though this also means non-answers can't be told apart from faithful ones by
  this score alone).
- Context precision: the judge marks each retrieved chunk (in retrieval-rank order) as relevant
  to the question or not, then scores rank-weighted average precision — the standard Ragas-style
  formula: sum(precision@k for each relevant k) / (total relevant chunks). Unlike retrieval
  hit-rate/MRR (which only check whether the *correct* doc was retrieved), this also penalizes
  irrelevant chunks cluttering the retrieved set, independent of gold Source Doc ID.
"""

import argparse
import csv
import json
import os
import re
import string
from collections import Counter
from pathlib import Path

import ollama

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW = ROOT / "eval" / "RAG" / "rag_eval_raw.json"
DEFAULT_OUT = ROOT / "eval" / "RAG" / "rag_eval_scored.csv"

EMBED_MODEL = "nomic-embed-text"
DEFAULT_JUDGE_MODEL = os.environ.get("RAG_GENERATION_MODEL", "qwen3.5:9b")

_FAITHFULNESS_SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "statement": {"type": "string"},
                    "supported": {"type": "boolean"},
                },
                "required": ["statement", "supported"],
            },
        },
    },
    "required": ["claims"],
}

_CONTEXT_RELEVANCE_SCHEMA = {
    "type": "object",
    "properties": {"relevance": {"type": "array", "items": {"type": "boolean"}}},
    "required": ["relevance"],
}


def _normalize(text: str) -> list[str]:
    text = text.lower()
    text = text.translate(str.maketrans("", "", string.punctuation))
    text = re.sub(r"\s+", " ", text).strip()
    return text.split()


def token_f1(a: str, b: str) -> float:
    tokens_a, tokens_b = _normalize(a), _normalize(b)
    if not tokens_a or not tokens_b:
        return 0.0
    common = Counter(tokens_a) & Counter(tokens_b)
    num_same = sum(common.values())
    if num_same == 0:
        return 0.0
    precision = num_same / len(tokens_a)
    recall = num_same / len(tokens_b)
    return 2 * precision * recall / (precision + recall)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    return 0.0 if norm_a == 0 or norm_b == 0 else dot / (norm_a * norm_b)


def embed_similarity(pairs: list[tuple[str, str]]) -> list[float]:
    """Batches both sides of every (generated, gold) pair into one embed call."""
    texts = [t for pair in pairs for t in pair]
    embeddings = ollama.embed(model=EMBED_MODEL, input=texts)["embeddings"]
    return [
        cosine_similarity(embeddings[2 * i], embeddings[2 * i + 1])
        for i in range(len(pairs))
    ]


def retrieval_hit_and_rank(gold_doc_id: str, citations: list[dict]) -> tuple[bool, int | None]:
    for rank, c in enumerate(citations, start=1):
        if c["source_doc_id"] == gold_doc_id:
            return True, rank
    return False, None


def _call_judge(judge_model: str, prompt: str, schema: dict) -> dict:
    response = ollama.chat(
        model=judge_model,
        messages=[{"role": "user", "content": prompt}],
        format=schema,
        think=False,
        # temperature=0 for judge-call reproducibility — we want consistent scoring, not
        # sampling diversity, across repeated eval runs.
        options={"num_predict": 1536, "temperature": 0},
    )
    return json.loads(response["message"]["content"])


def _numbered_contexts(contexts: list[dict]) -> str:
    return "\n\n".join(
        f"[Passage {i + 1}] (title={c['title']!r})\n{c['content']}"
        for i, c in enumerate(contexts)
    )


def judge_faithfulness(judge_model: str, question: str, answer: str, contexts: list[dict]) -> tuple[float, int]:
    """Returns (faithfulness_score, num_claims)."""
    prompt = (
        "You are evaluating whether an AI-generated answer is faithful to the given source "
        "passages — i.e. it makes no claims that go beyond what the passages state.\n\n"
        f"Question: {question}\n\n"
        f"Source passages:\n{_numbered_contexts(contexts)}\n\n"
        f"Answer to evaluate: {answer}\n\n"
        "Break the answer down into its individual atomic factual claims. For each claim, "
        "decide whether it is directly supported by the source passages above (true) or not "
        "supported / not verifiable from the passages (false). If the answer makes no factual "
        "claims (e.g. it says it doesn't know), return an empty claims list."
    )
    payload = _call_judge(judge_model, prompt, _FAITHFULNESS_SCHEMA)
    claims = payload.get("claims", [])
    if not claims:
        return 1.0, 0
    supported = sum(1 for c in claims if c.get("supported"))
    return supported / len(claims), len(claims)


def context_precision_from_relevance(relevance: list[bool]) -> float:
    total_relevant = sum(relevance)
    if total_relevant == 0:
        return 0.0
    hits = 0
    precisions = []
    for k, is_relevant in enumerate(relevance, start=1):
        if is_relevant:
            hits += 1
            precisions.append(hits / k)
    return sum(precisions) / total_relevant


def judge_context_precision(judge_model: str, question: str, contexts: list[dict]) -> float:
    prompt = (
        "You are evaluating whether retrieved source passages are relevant to answering a "
        "question.\n\n"
        f"Question: {question}\n\n"
        "For each of the following passages, listed in retrieval order, decide whether it "
        "contains information relevant to answering the question.\n\n"
        f"{_numbered_contexts(contexts)}\n\n"
        f"Return a `relevance` array with exactly {len(contexts)} boolean entries, one per "
        "passage in the same order as listed above."
    )
    payload = _call_judge(judge_model, prompt, _CONTEXT_RELEVANCE_SCHEMA)
    relevance = payload.get("relevance", [])
    if len(relevance) != len(contexts):
        # a malformed judge response (wrong length) is treated as no signal — better to score
        # this question 0.0 than silently misalign relevance flags to the wrong passages.
        return 0.0
    return context_precision_from_relevance(relevance)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--no-llm-judge", action="store_true")
    args = parser.parse_args()

    if not args.raw.exists():
        raise SystemExit(f"raw results not found: {args.raw} (did you docker cp it out?)")

    results = json.loads(args.raw.read_text(encoding="utf-8"))
    similarities = embed_similarity([(r["answer"], r["gold_answer"]) for r in results])

    rows = []
    for i, (r, similarity) in enumerate(zip(results, similarities), start=1):
        hit, rank = retrieval_hit_and_rank(r["gold_source_doc_id"], r["citations"])
        row = {
            "number": r["number"],
            "status": r["status"],
            "retrieval_hit": hit,
            "retrieval_rank": rank,
            "token_f1": round(token_f1(r["answer"], r["gold_answer"]), 4),
            "cosine_similarity": round(similarity, 4),
            "faithfulness": None,
            "num_claims": None,
            "context_precision": None,
            "retrieval_seconds": r["timing"]["retrieval_seconds"] if r["timing"] else None,
            "generation_seconds": r["timing"]["generation_seconds"] if r["timing"] else None,
            "total_seconds": r["timing"]["total_seconds"] if r["timing"] else None,
        }
        contexts = r.get("retrieved_contexts") or []
        if not args.no_llm_judge and r["status"] == "ok" and contexts:
            faithfulness, num_claims = judge_faithfulness(args.judge_model, r["question"], r["answer"], contexts)
            context_precision = judge_context_precision(args.judge_model, r["question"], contexts)
            row["faithfulness"] = round(faithfulness, 4)
            row["num_claims"] = num_claims
            row["context_precision"] = round(context_precision, 4)
        rows.append(row)
        print(f"scored question {i:2d}/{len(results)}"
              + (f": faithfulness={row['faithfulness']} context_precision={row['context_precision']}"
                 if row["faithfulness"] is not None else " (llm judge skipped)"))

    n = len(rows)
    hit_rate = sum(row["retrieval_hit"] for row in rows) / n
    mrr = sum((1 / row["retrieval_rank"]) if row["retrieval_rank"] else 0.0 for row in rows) / n
    mean_f1 = sum(row["token_f1"] for row in rows) / n
    mean_sim = sum(row["cosine_similarity"] for row in rows) / n
    error_count = sum(1 for row in rows if row["status"] != "ok")

    print(f"\nscored {n} questions ({error_count} returned status != 'ok')\n")
    print(f"{'metric':<24}{'value':>10}")
    print(f"{'retrieval hit-rate':<24}{hit_rate:>10.3f}")
    print(f"{'retrieval MRR':<24}{mrr:>10.3f}")
    print(f"{'mean token-F1':<24}{mean_f1:>10.3f}")
    print(f"{'mean cosine similarity':<24}{mean_sim:>10.3f}")

    judged = [row for row in rows if row["faithfulness"] is not None]
    if judged:
        mean_faithfulness = sum(row["faithfulness"] for row in judged) / len(judged)
        mean_precision = sum(row["context_precision"] for row in judged) / len(judged)
        print(f"{'mean faithfulness':<24}{mean_faithfulness:>10.3f}")
        print(f"{'mean context precision':<24}{mean_precision:>10.3f}")

    timings = [row for row in rows if row["total_seconds"] is not None]
    if timings:
        for key in ("retrieval_seconds", "generation_seconds", "total_seconds"):
            mean_t = sum(row[key] for row in timings) / len(timings)
            print(f"{'mean ' + key:<24}{mean_t:>10.2f}")

    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nwrote per-question metrics to {args.out}")


if __name__ == "__main__":
    main()
