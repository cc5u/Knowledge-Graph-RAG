from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]

SUPPORTED_METRICS = (
    "faithfulness",
    "factual_correctness",
    "context_precision",
    "context_recall",
    "noise_sensitivity",
)


def metric_arguments(metric_name: str, record: dict[str, Any]) -> dict[str, Any]:
    common = {
        "user_input": record["user_input"],
        "response": record["response"],
        "reference": record["reference"],
        "retrieved_contexts": record["retrieved_contexts"],
    }
    fields = {
        "faithfulness": ("user_input", "response", "retrieved_contexts"),
        "factual_correctness": ("response", "reference"),
        "context_precision": ("user_input", "reference", "retrieved_contexts"),
        "context_recall": ("user_input", "reference", "retrieved_contexts"),
        "noise_sensitivity": (
            "user_input",
            "response",
            "reference",
            "retrieved_contexts",
        ),
    }[metric_name]
    return {field: common[field] for field in fields}


def _build_scorers(
    metric_names: list[str],
    model: str,
    base_url: str,
    max_tokens: int | None,
):
    try:
        from openai import AsyncOpenAI
        from ragas.llms import llm_factory
        from ragas.metrics.collections import (
            ContextPrecision,
            ContextRecall,
            Faithfulness,
            FactualCorrectness,
            NoiseSensitivity,
        )
    except ImportError as error:
        raise SystemExit(
            "Ragas evaluation dependencies are missing; install "
            "eval/ragas/requirements.txt"
        ) from error

    normalized_base_url = base_url.rstrip("/")
    if not normalized_base_url.endswith("/v1"):
        normalized_base_url += "/v1"
    # Ragas collection metrics call the judge through ``agenerate`` internally, so the
    # OpenAI-compatible Ollama client must be asynchronous as well. A synchronous client
    # constructs successfully but makes every metric fail at scoring time.
    client = AsyncOpenAI(api_key="ollama", base_url=normalized_base_url)
    model_args: dict[str, Any] = {"temperature": 0}
    if max_tokens is not None:
        model_args["max_tokens"] = max_tokens
    llm = llm_factory(model, provider="openai", client=client, **model_args)
    factories = {
        "faithfulness": Faithfulness,
        "factual_correctness": FactualCorrectness,
        "context_precision": ContextPrecision,
        "context_recall": ContextRecall,
        "noise_sensitivity": NoiseSensitivity,
    }
    return {name: factories[name](llm=llm) for name in metric_names}


def _read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _score_value(result: Any) -> tuple[Any, str | None]:
    value = getattr(result, "value", result)
    reason = getattr(result, "reason", None)
    return value, reason


async def _score_metrics(
    scorers: dict[str, Any], record: dict[str, Any]
) -> dict[str, Any]:
    async def score_one(metric_name: str, scorer: Any) -> tuple[str, Any, str | None]:
        try:
            result = await scorer.ascore(**metric_arguments(metric_name, record))
            value, reason = _score_value(result)
            return metric_name, value, reason
        except Exception as error:
            return metric_name, None, str(error)

    results = await asyncio.gather(
        *(score_one(name, scorer) for name, scorer in scorers.items())
    )
    scored: dict[str, Any] = {}
    for metric_name, value, reason_or_error in results:
        scored[metric_name] = value
        if reason_or_error:
            suffix = "reason" if value is not None else "error"
            scored[f"{metric_name}_{suffix}"] = reason_or_error
    return scored


def _write_summary(records: list[dict[str, Any]], path: Path) -> None:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[record["variant"]].append(record)
    summary = {}
    for variant, selected in sorted(groups.items()):
        summary[variant] = {"questions": len(selected)}
        for metric in SUPPORTED_METRICS:
            values = [
                float(record[metric])
                for record in selected
                if isinstance(record.get(metric), (int, float))
            ]
            if values:
                summary[variant][metric] = statistics.fmean(values)
    path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Score traced RAG experiment records with Ragas and an Ollama judge."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "output/evaluation/ragas/architecture2/raw_results.jsonl",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "output/evaluation/ragas/architecture2/ragas_scores.jsonl",
    )
    parser.add_argument(
        "--metrics",
        nargs="+",
        choices=SUPPORTED_METRICS,
        default=SUPPORTED_METRICS[:4],
    )
    parser.add_argument(
        "--judge-model",
        default=os.environ.get("RAGAS_JUDGE_MODEL", "gemma3:4b"),
    )
    parser.add_argument(
        "--ollama-host",
        default=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        help="Optional judge output-token limit (useful for long faithfulness traces).",
    )
    parser.add_argument("--question-id", help="Score only one question ID.")
    parser.add_argument(
        "--variant", choices=("vector", "hybrid"), help="Score only one variant."
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Discard an existing JSONL output instead of resuming completed pairs.",
    )
    args = parser.parse_args()

    records = _read_records(args.input)
    if args.question_id:
        records = [
            record for record in records if record["question_id"] == args.question_id
        ]
    if args.variant:
        records = [record for record in records if record["variant"] == args.variant]
    if args.limit is not None:
        records = records[: args.limit]
    scorers = _build_scorers(
        args.metrics,
        args.judge_model,
        args.ollama_host,
        args.max_tokens,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.no_resume:
        args.output.write_text("", encoding="utf-8")
    completed = {
        (record["question_id"], record["variant"])
        for record in _read_records(args.output)
    }
    with args.output.open("a", encoding="utf-8") as output:
        for record in records:
            key = (record["question_id"], record["variant"])
            if key in completed:
                continue
            scored = dict(record)
            scored["ragas_judge_model"] = args.judge_model
            scored["ragas_metrics"] = list(args.metrics)
            if record["status"] != "ok":
                scored["ragas_error"] = "RAG response status was not ok"
            else:
                scored.update(asyncio.run(_score_metrics(scorers, record)))
            output.write(json.dumps(scored, ensure_ascii=False) + "\n")
            output.flush()
            print(f"{record['question_id']} {record['variant']}: Ragas scored")

    scored_records = _read_records(args.output)
    csv_path = args.output.with_suffix(".csv")
    fieldnames = sorted({key for record in scored_records for key in record})
    with csv_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(scored_records)
    summary_path = args.output.with_name("ragas_summary.json")
    _write_summary(scored_records, summary_path)
    print(f"Ragas records: {args.output}")
    print(f"Ragas CSV: {csv_path}")
    print(f"Ragas summary: {summary_path}")


if __name__ == "__main__":
    main()
