"""Analyzes eval/scalability/scalability_results.csv (produced by check_scalability.py) to
characterize how indexing time grows as the corpus grows, and which resulting
graph/concept metric best explains that growth.

Runs on the host — unlike check_scalability.py, this only reads a CSV, so none
of the ingest/extractor/entity_resolution/graphdb dependencies are needed.

Requires: pandas, numpy, matplotlib (not part of backend/requirements*.txt,
since those define the container image and this is a host-side analysis tool).
    pip install pandas numpy matplotlib

Usage:
    python eval/scalability/analyze_scalability.py [--csv PATH] [--out-dir DIR]

Note on column naming: despite the header, the "notes" column in the CSV holds
the step index / cumulative PDF count (1..12), not a note count — the actual
concept/note count is in the "concepts" column. This script treats "notes" as
the PDF-count x-axis and never correlates it as a metric.
"""

import argparse
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = ROOT / "eval" / "scalability" / "scalability_results.csv"
DEFAULT_OUT_DIR = ROOT / "eval" / "scalability" / "plots"

TIME_COLUMNS = ["time_extract", "time_resolve", "time_total"]
METRIC_COLUMNS = ["concepts", "entities", "related_edges", "partof_edges", "candidate_pairs"]
METRIC_STEP_COLUMNS = [f"{c}_step" for c in METRIC_COLUMNS]
PDF_COUNT_COLUMN = "notes"  # cumulative PDF count, despite the column's name

# time_extract times ingest+extract combined (see check_scalability.py) — there is
# no standalone ingest timer, so it stands in for "ingest" here.
INGEST_TIME_COLUMNS = ["time_extract", "time_resolve"]
DOC_SIZE_COLUMNS = ["pages", "pictures"]
DOC_SIZE_STEP_COLUMNS = ["pages_step", "pictures_step"]

# candidate_pairs/llm_judge_calls are entity_resolution-stage outputs, so pairing
# them against all three timing columns (not just time_resolve) shows whether
# resolution cost leaks into the other stages too.
RESOLUTION_LOAD_COLUMNS = ["candidate_pairs", "llm_judge_calls"]


def _r_squared(y: np.ndarray, y_fit: np.ndarray) -> float:
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    if ss_tot == 0:
        return 1.0
    return 1.0 - ss_res / ss_tot


def _fit_report(x: np.ndarray, y: np.ndarray, degree: int) -> tuple[np.ndarray, float]:
    coeffs = np.polyfit(x, y, degree)
    y_fit = np.polyval(coeffs, x)
    return coeffs, _r_squared(y, y_fit)


def analyze_time_vs_pdf_count(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    x = df[PDF_COUNT_COLUMN].to_numpy(dtype=float)
    rows = []

    fig, ax = plt.subplots(figsize=(7, 5))
    for col in TIME_COLUMNS:
        y = df[col].to_numpy(dtype=float)
        _, linear_r2 = _fit_report(x, y, 1)
        _, quad_r2 = _fit_report(x, y, 2)
        rows.append(
            {"timing_column": col, "linear_r2": linear_r2, "quadratic_r2": quad_r2}
        )
        ax.plot(x, y, marker="o", label=col)

    ax.set_xlabel("cumulative PDFs indexed")
    ax.set_ylabel("seconds")
    ax.set_title("Indexing time vs corpus size")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "time_vs_pdf_count.png", dpi=150)
    plt.close(fig)

    return rows


def _time_total_vs_columns(
    df: pd.DataFrame, out_dir: Path, columns: list[str], title: str, filename: str,
) -> list[dict]:
    y = df["time_total"].to_numpy(dtype=float)
    rows = []

    fig, axes = plt.subplots(1, len(columns), figsize=(4 * len(columns), 4))
    for ax, col in zip(axes, columns):
        x = df[col].to_numpy(dtype=float)
        corr = np.corrcoef(x, y)[0, 1] if np.std(x) > 0 else float("nan")
        (slope, intercept), r2 = _fit_report(x, y, 1)
        rows.append(
            {"metric": col, "pearson_r": corr, "slope": slope, "intercept": intercept, "linear_r2": r2}
        )

        ax.scatter(x, y)
        ax.set_xlabel(col)
        ax.set_ylabel("time_total (s)")
        ax.set_title(f"r={corr:.2f}")

    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(out_dir / filename, dpi=150)
    plt.close(fig)

    return sorted(rows, key=lambda r: abs(r["pearson_r"]) if r["pearson_r"] == r["pearson_r"] else -1, reverse=True)


def analyze_time_vs_metrics(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _time_total_vs_columns(
        df, out_dir, METRIC_COLUMNS,
        title="time_total vs graph/concept metrics (cumulative)",
        filename="time_vs_metrics.png",
    )


def analyze_time_vs_metrics_step(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _time_total_vs_columns(
        df, out_dir, METRIC_STEP_COLUMNS,
        title="time_total vs graph/concept metrics added that step (not cumulative)",
        filename="time_vs_metrics_step.png",
    )


def _grid_scatter(
    df: pd.DataFrame, out_dir: Path,
    time_cols: list[str], x_cols: list[str],
    x_label_prefix: str, title: str, filename: str,
) -> list[dict]:
    rows = []

    fig, axes = plt.subplots(
        len(time_cols), len(x_cols),
        figsize=(4.5 * len(x_cols), 4 * len(time_cols)),
        squeeze=False,
    )
    for row_idx, time_col in enumerate(time_cols):
        y = df[time_col].to_numpy(dtype=float)
        for col_idx, x_col in enumerate(x_cols):
            ax = axes[row_idx][col_idx]
            x = df[x_col].to_numpy(dtype=float)
            corr = np.corrcoef(x, y)[0, 1] if np.std(x) > 0 else float("nan")
            (slope, intercept), r2 = _fit_report(x, y, 1)
            rows.append(
                {
                    "time_column": time_col, "x_column": x_col,
                    "pearson_r": corr, "slope": slope, "intercept": intercept, "linear_r2": r2,
                }
            )

            ax.scatter(x, y)
            ax.set_xlabel(f"{x_label_prefix}{x_col}")
            ax.set_ylabel(f"{time_col} (s)")
            ax.set_title(f"r={corr:.2f}")

    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(out_dir / filename, dpi=150)
    plt.close(fig)

    return sorted(rows, key=lambda r: abs(r["pearson_r"]) if r["pearson_r"] == r["pearson_r"] else -1, reverse=True)


def analyze_time_vs_doc_size(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _grid_scatter(
        df, out_dir, INGEST_TIME_COLUMNS, DOC_SIZE_COLUMNS,
        x_label_prefix="cumulative ",
        title="indexing time vs cumulative pages/pictures",
        filename="time_vs_pages_pictures.png",
    )


def analyze_ingest_time_vs_doc_size_per_step(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _grid_scatter(
        df, out_dir, ["time_extract"], DOC_SIZE_STEP_COLUMNS,
        x_label_prefix="",
        title="ingest+extract time vs pages/pictures added that step (not cumulative)",
        filename="ingest_time_vs_pages_pictures_per_step.png",
    )


def analyze_extract_time_vs_concepts(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _grid_scatter(
        df, out_dir, ["time_extract"], ["concepts", "concepts_step"],
        x_label_prefix="",
        title="time_extract vs concept count (cumulative and per-step)",
        filename="extract_time_vs_concepts.png",
    )


def analyze_time_vs_resolution_load(df: pd.DataFrame, out_dir: Path) -> list[dict]:
    return _grid_scatter(
        df, out_dir, TIME_COLUMNS, RESOLUTION_LOAD_COLUMNS,
        x_label_prefix="",
        title="indexing time vs candidate_pairs / llm_judge_calls",
        filename="time_vs_pairs_judge_calls.png",
    )


def analyze_pairs_vs_judge_calls(df: pd.DataFrame, out_dir: Path) -> dict:
    x = df["candidate_pairs"].to_numpy(dtype=float)
    y = df["llm_judge_calls"].to_numpy(dtype=float)
    corr = np.corrcoef(x, y)[0, 1] if np.std(x) > 0 else float("nan")
    (slope, intercept), r2 = _fit_report(x, y, 1)

    fig, ax = plt.subplots(figsize=(6, 5))
    ax.scatter(x, y)
    ax.set_xlabel("candidate_pairs")
    ax.set_ylabel("llm_judge_calls (fresh, uncached)")
    ax.set_title(f"candidate_pairs vs llm_judge_calls (r={corr:.2f})")
    fig.tight_layout()
    fig.savefig(out_dir / "pairs_vs_judge_calls.png", dpi=150)
    plt.close(fig)

    return {"pearson_r": corr, "slope": slope, "intercept": intercept, "linear_r2": r2}


def _print_grid_rows(label: str, rows: list[dict]) -> None:
    print(f"\n{label} (ranked by |correlation|):")
    print(f"  {'time_column':<14} {'x_column':<16} {'pearson r':>10} {'slope':>10} {'linear R2':>10}")
    for row in rows:
        print(
            f"  {row['time_column']:<14} {row['x_column']:<16} "
            f"{row['pearson_r']:>10.3f} {row['slope']:>10.4f} {row['linear_r2']:>10.3f}"
        )


def print_summary(
    pdf_count_rows: list[dict], metric_rows: list[dict],
    doc_size_rows: list[dict] | None = None,
    resolution_load_rows: list[dict] | None = None,
    pairs_vs_judge: dict | None = None,
    doc_size_step_rows: list[dict] | None = None,
    metric_step_rows: list[dict] | None = None,
    extract_vs_concepts_rows: list[dict] | None = None,
) -> None:
    print("Time vs PDF count (growth shape):")
    print(f"  {'column':<14} {'linear R2':>10} {'quadratic R2':>13}")
    for row in pdf_count_rows:
        print(f"  {row['timing_column']:<14} {row['linear_r2']:>10.3f} {row['quadratic_r2']:>13.3f}")

    print("\ntime_total vs metric (ranked by |correlation|):")
    print(f"  {'metric':<16} {'pearson r':>10} {'slope':>10} {'linear R2':>10}")
    for row in metric_rows:
        print(f"  {row['metric']:<16} {row['pearson_r']:>10.3f} {row['slope']:>10.4f} {row['linear_r2']:>10.3f}")

    if metric_rows:
        top = metric_rows[0]
        print(f"\nstrongest correlate: {top['metric']}, r={top['pearson_r']:.3f}")

    if doc_size_rows:
        _print_grid_rows("time vs cumulative pages/pictures", doc_size_rows)

    if resolution_load_rows:
        _print_grid_rows("time vs candidate_pairs / llm_judge_calls", resolution_load_rows)

    if pairs_vs_judge:
        print(
            f"\ncandidate_pairs vs llm_judge_calls: r={pairs_vs_judge['pearson_r']:.3f} "
            f"slope={pairs_vs_judge['slope']:.4f} linear_r2={pairs_vs_judge['linear_r2']:.3f}"
        )

    if doc_size_step_rows:
        _print_grid_rows("time_extract vs pages/pictures added that step (non-cumulative)", doc_size_step_rows)

    if metric_step_rows:
        print("\ntime_total vs metric added that step, non-cumulative (ranked by |correlation|):")
        print(f"  {'metric':<20} {'pearson r':>10} {'slope':>10} {'linear R2':>10}")
        for row in metric_step_rows:
            print(f"  {row['metric']:<20} {row['pearson_r']:>10.3f} {row['slope']:>10.4f} {row['linear_r2']:>10.3f}")

    if extract_vs_concepts_rows:
        _print_grid_rows("time_extract vs concept count (cumulative and per-step)", extract_vs_concepts_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    if not args.csv.exists():
        raise FileNotFoundError(
            f"{args.csv} not found — run eval/scalability/check_scalability.py inside the backend "
            "container first to generate it."
        )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(args.csv)

    pdf_count_rows = analyze_time_vs_pdf_count(df, args.out_dir)
    metric_rows = analyze_time_vs_metrics(df, args.out_dir)
    doc_size_rows = None
    if all(col in df.columns for col in DOC_SIZE_COLUMNS):
        doc_size_rows = analyze_time_vs_doc_size(df, args.out_dir)
    resolution_load_rows = None
    if all(col in df.columns for col in RESOLUTION_LOAD_COLUMNS):
        resolution_load_rows = analyze_time_vs_resolution_load(df, args.out_dir)
    pairs_vs_judge = None
    if all(col in df.columns for col in RESOLUTION_LOAD_COLUMNS):
        pairs_vs_judge = analyze_pairs_vs_judge_calls(df, args.out_dir)
    doc_size_step_rows = None
    if all(col in df.columns for col in DOC_SIZE_STEP_COLUMNS):
        doc_size_step_rows = analyze_ingest_time_vs_doc_size_per_step(df, args.out_dir)
    metric_step_rows = None
    if all(col in df.columns for col in METRIC_STEP_COLUMNS):
        metric_step_rows = analyze_time_vs_metrics_step(df, args.out_dir)
    extract_vs_concepts_rows = None
    if all(col in df.columns for col in ["concepts", "concepts_step"]):
        extract_vs_concepts_rows = analyze_extract_time_vs_concepts(df, args.out_dir)
    print_summary(
        pdf_count_rows, metric_rows, doc_size_rows, resolution_load_rows, pairs_vs_judge,
        doc_size_step_rows, metric_step_rows, extract_vs_concepts_rows,
    )
    print(f"\nplots written to {args.out_dir}")


if __name__ == "__main__":
    main()
