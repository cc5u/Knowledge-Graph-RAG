"""Compares entity_resolution's predicted output (resolved_entities.json) against a hand-
labeled gold partition (eval/gold_clustering/gold_labels.csv, produced by generate_gold_labeling_template.py).

Runs on the host — pure stdlib + eval/gold_clustering/coref_metrics.py (numpy, scipy), no project import
dependency, mirroring eval/scalability/analyze_scalability.py's host-side pattern. Both input files must
first be copied out of the container (see eval/gold_clustering/generate_gold_labeling_template.py's docstring
for the docker cp commands — copy resolved_entities.json the same way, from
/app/output/entity_resolution/resolved_entities.json).

Requires: numpy, scipy (not part of backend/requirements*.txt — see eval/gold_clustering/coref_metrics.py).
    pip install numpy scipy

Usage:
    python eval/gold_clustering/evaluate_gold_entities.py [--manifest PATH] [--gold PATH]

Gold rule (the same one used to fill in eval/gold_clustering/gold_labels.csv): two concept notes are the same
gold entity if they share both chapter and term; related if they share only term (different
chapter); unrelated otherwise.

Part A scores the same_entity clustering (entities[].member_concept_ids in the manifest)
against gold (chapter, term) groups with MUC, B-cubed, and CEAFe (see coref_metrics.py), plus
their CoNLL-F1 average. Part B scores the related_to edges (relations[] in the manifest)
against gold same-term-different-chapter pairs as a 3-way (same_entity/related/unrelated)
pairwise classification over every concept_id pair, reporting the confusion matrix and
precision/recall/F1 per class — `related` is the metric of interest here, since same_entity is
already covered by Part A and unrelated is just the large default class.
"""

import argparse
import csv
import itertools
import json
from pathlib import Path

from coref_metrics import b_cubed, ceafe, f1, muc

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "eval" / "gold_clustering" / "resolved_entities.json"
DEFAULT_GOLD = ROOT / "eval" / "gold_clustering" / "gold_labels.csv"

RELATIONS = ("same_entity", "related", "unrelated")


def _normalize_term(term: str) -> str:
    return term.strip().casefold()


def load_gold(path: Path) -> dict[str, tuple[str, str]]:
    """Returns concept_id -> (chapter, normalized_term)."""
    gold: dict[str, tuple[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            concept_id = row["concept_id"]
            term = _normalize_term(row["term"])
            if not term:
                raise SystemExit(f"empty term for concept_id={concept_id} in {path}")
            gold[concept_id] = (row["chapter"].strip(), term)
    return gold


def load_predicted(path: Path) -> tuple[dict[str, list[str]], set[frozenset[str]]]:
    """Returns (entity_id -> member concept_ids, set of related entity_id pairs)."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    entities = {e["entity_id"]: e["member_concept_ids"] for e in manifest["entities"]}
    relation_pairs = {
        frozenset((r["source_entity_id"], r["target_entity_id"])) for r in manifest["relations"]
    }
    return entities, relation_pairs


def _preview(s: set[str]) -> str:
    items = sorted(s)
    return f"{items[:5]}{' ...' if len(items) > 5 else ''}"


def _restrict_to_gold(
    gold_ids: set[str], predicted_clusters: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Gold labels may cover a sample of the manifest's concept_ids, not all of them (hand-
    labeling the full corpus doesn't scale) — restrict predicted clusters down to gold's
    concept_ids before scoring, dropping members outside the sample and any entity left with
    no gold-covered members. Every gold id must still exist in the manifest, though: a gold id
    missing entirely means the gold file is stale, not just sampled smaller."""
    predicted_ids = {cid for members in predicted_clusters.values() for cid in members}
    missing_in_pred = gold_ids - predicted_ids
    if missing_in_pred:
        raise SystemExit(
            "gold labels reference concept_ids absent from the manifest — the gold file is "
            "likely stale (re-run generate_gold_labeling_template.py against the current "
            f"extraction). in gold but not manifest: {_preview(missing_in_pred)}"
        )
    restricted = {
        entity_id: [cid for cid in members if cid in gold_ids]
        for entity_id, members in predicted_clusters.items()
    }
    restricted = {entity_id: members for entity_id, members in restricted.items() if members}
    excluded = len(predicted_ids) - len(gold_ids)
    if excluded:
        print(f"(scoring {len(gold_ids)} of {len(predicted_ids)} predicted concept notes — "
              f"the rest aren't in the gold sample)")
    return restricted


def _gold_clusters(gold: dict[str, tuple[str, str]]) -> dict[tuple[str, str], list[str]]:
    clusters: dict[tuple[str, str], list[str]] = {}
    for concept_id, key in gold.items():
        clusters.setdefault(key, []).append(concept_id)
    return clusters


def score_clustering(
    gold_clusters: dict[tuple[str, str], list[str]], predicted_clusters: dict[str, list[str]]
) -> tuple[dict[str, tuple[float, float, float]], float]:
    gold_list = list(gold_clusters.values())
    pred_list = list(predicted_clusters.values())
    mention_to_gold = {cid: key for key, members in gold_clusters.items() for cid in members}
    mention_to_pred = {cid: key for key, members in predicted_clusters.items() for cid in members}

    results: dict[str, tuple[float, float, float]] = {}
    for name, fn in (("MUC", muc), ("B-cubed", b_cubed)):
        p_num, p_den = fn(pred_list, mention_to_gold)
        r_num, r_den = fn(gold_list, mention_to_pred)
        p = 0.0 if p_den == 0 else p_num / p_den
        r = 0.0 if r_den == 0 else r_num / r_den
        results[name] = (p, r, f1(p_num, p_den, r_num, r_den))

    p_num, p_den, r_num, r_den = ceafe(pred_list, gold_list)
    p = 0.0 if p_den == 0 else p_num / p_den
    r = 0.0 if r_den == 0 else r_num / r_den
    results["CEAFe"] = (p, r, f1(p_num, p_den, r_num, r_den))

    conll_f1 = sum(v[2] for v in results.values()) / len(results)
    return results, conll_f1


def score_relations(
    gold: dict[str, tuple[str, str]],
    predicted_clusters: dict[str, list[str]],
    relation_pairs: set[frozenset[str]],
) -> dict[str, dict[str, int]]:
    concept_to_entity = {
        cid: entity_id for entity_id, members in predicted_clusters.items() for cid in members
    }

    def gold_relation(a: str, b: str) -> str:
        (chapter_a, term_a), (chapter_b, term_b) = gold[a], gold[b]
        if chapter_a == chapter_b and term_a == term_b:
            return "same_entity"
        return "related" if term_a == term_b else "unrelated"

    def predicted_relation(a: str, b: str) -> str:
        entity_a, entity_b = concept_to_entity[a], concept_to_entity[b]
        if entity_a == entity_b:
            return "same_entity"
        return "related" if frozenset((entity_a, entity_b)) in relation_pairs else "unrelated"

    confusion = {g: {p: 0 for p in RELATIONS} for g in RELATIONS}
    for a, b in itertools.combinations(sorted(gold), 2):
        confusion[gold_relation(a, b)][predicted_relation(a, b)] += 1
    return confusion


def _prf_from_confusion(confusion: dict[str, dict[str, int]], label: str) -> tuple[float, float, float]:
    tp = confusion[label][label]
    p_den = sum(confusion[g][label] for g in RELATIONS)
    r_den = sum(confusion[label].values())
    p = 0.0 if p_den == 0 else tp / p_den
    r = 0.0 if r_den == 0 else tp / r_den
    return p, r, f1(tp, p_den, tp, r_den)


def _fmt(x: float) -> str:
    return "     -" if x != x else f"{x:>6.3f}"  # x != x is the NaN check


def _print_prf_table(title: str, rows: dict[str, tuple[float, float, float]]) -> None:
    print(f"\n{title}")
    print(f"{'metric':<16}{'precision':>10}{'recall':>10}{'f1':>10}")
    for name, (p, r, f) in rows.items():
        print(f"{name:<16}{_fmt(p):>10}{_fmt(r):>10}{_fmt(f):>10}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    if not args.manifest.exists():
        raise SystemExit(f"manifest not found: {args.manifest} (did you docker cp it out?)")
    if not args.gold.exists():
        raise SystemExit(f"gold labels not found: {args.gold} (see eval/gold_clustering/generate_gold_labeling_template.py)")

    gold = load_gold(args.gold)
    predicted_clusters, relation_pairs = load_predicted(args.manifest)
    predicted_clusters = _restrict_to_gold(set(gold), predicted_clusters)

    clustering_results, conll_f1 = score_clustering(_gold_clusters(gold), predicted_clusters)
    clustering_results["CoNLL-F1 (avg)"] = (float("nan"), float("nan"), conll_f1)
    _print_prf_table("Part A -- entity clustering (same_entity)", clustering_results)

    confusion = score_relations(gold, predicted_clusters, relation_pairs)
    print("\nPart B -- pairwise relation confusion matrix (rows=gold, cols=predicted)")
    header = "".join(f"{p:>14}" for p in RELATIONS)
    print(f"{'':<14}{header}")
    for g in RELATIONS:
        row = "".join(f"{confusion[g][p]:>14}" for p in RELATIONS)
        print(f"{g:<14}{row}")

    relation_prf = {label: _prf_from_confusion(confusion, label) for label in RELATIONS}
    _print_prf_table("Part B -- per-class precision/recall/F1 (focus: related)", relation_prf)


if __name__ == "__main__":
    main()
