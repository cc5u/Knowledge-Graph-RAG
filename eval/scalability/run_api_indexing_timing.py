"""Times the real backend indexing API end-to-end: uploads the 12-doc eval corpus
one PDF at a time via POST /api/v1/indexing-jobs, polls each job to completion via
GET /api/v1/indexing-jobs/{job_id}, and records wall-clock time per call.

Runs on the host (only needs `requests`); the stack must already be up:
    docker compose -f backend/compose.yaml -f backend/compose.nvidia.yaml up -d

Usage:
    python eval/scalability/run_api_indexing_timing.py [--base-url http://localhost:8000]
"""

import argparse
import csv
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "eval" / "scalability" / "corpus"
RESULTS_CSV = ROOT / "eval" / "scalability" / "api_indexing_timing_results.csv"

DOCS_IN_ORDER = [
    "CH2_Sec1.pdf", "CH2_Sec2.pdf", "CH2_Sec3.pdf",
    "CH3_Sec1.pdf", "CH3_Sec2.pdf", "CH3_Sec3.pdf", "CH3_Sec4.pdf",
    "CH6_Sec1.pdf", "CH6_Sec2.pdf", "CH6_Sec3.pdf", "CH6_Sec4.pdf", "CH6_Sec5.pdf",
]

TERMINAL_STATUSES = {"succeeded", "partial", "failed", "canceled"}


def submit_job(base_url: str, doc_path: Path) -> str:
    with doc_path.open("rb") as f:
        resp = requests.post(
            f"{base_url}/api/v1/indexing-jobs",
            files={"files": (doc_path.name, f, "application/pdf")},
        )
    resp.raise_for_status()
    return resp.json()["job_id"]


def poll_job(base_url: str, job_id: str, interval: float = 2.0) -> dict:
    while True:
        resp = requests.get(f"{base_url}/api/v1/indexing-jobs/{job_id}")
        resp.raise_for_status()
        data = resp.json()
        if data["status"] in TERMINAL_STATUSES:
            return data
        time.sleep(interval)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()

    missing = [d for d in DOCS_IN_ORDER if not (CORPUS_DIR / d).exists()]
    if missing:
        raise FileNotFoundError(f"missing corpus docs in {CORPUS_DIR}: {missing}")

    ready = requests.get(f"{args.base_url}/health/ready")
    ready.raise_for_status()

    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["step", "doc_name", "job_id", "time_total", "status", "error"])

        for i, doc_name in enumerate(DOCS_IN_ORDER, start=1):
            t0 = time.monotonic()
            job_id = submit_job(args.base_url, CORPUS_DIR / doc_name)
            result = poll_job(args.base_url, job_id)
            t1 = time.monotonic()

            writer.writerow([i, doc_name, job_id, t1 - t0, result["status"], result.get("error") or ""])
            f.flush()

            print(f"step {i:2d}/12 ({doc_name}): status={result['status']:<10} time={t1 - t0:7.1f}s")

    print(f"\ndone — results written to {RESULTS_CSV}")


if __name__ == "__main__":
    main()
