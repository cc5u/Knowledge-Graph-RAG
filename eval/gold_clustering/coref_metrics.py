"""MUC, B-cubed, and CEAFe coreference-clustering metrics, plus the f1 helper used to turn
each metric's (numerator, denominator) pair into precision/recall/F1.

Vendored (not pip-installed) from ns-moosavi/coval, coval/eval/evaluator.py, commit as of
2026-08 (https://github.com/ns-moosavi/coval), MIT License, Copyright 2018 Nafise Sadat
Moosavi. See the metrics defined in Moosavi & Strube, "Which Coreference Evaluation Metric
Do You Trust? A Proposal for a Link-based Entity Aware Metric" (ACL 2016).

Vendored instead of depending on `pip install coval`: the PyPI package name "coval" is
squatted by an unrelated project (an "intelligent code generation" tool), not this scorer —
`pip install coval` would silently install the wrong, unrelated package.

Requires: numpy, scipy (host-side only — see eval/gold_clustering/evaluate_gold_entities.py, which is the
only caller; not part of backend/requirements*.txt since those define the container image).

All three metrics take clusters as lists of hashable mention ids (here, concept_ids) and a
mention -> gold-cluster-id map, and return a (numerator, denominator) pair for precision or
recall — see f1() to combine. Each metric is only ever called twice (once with clusters=
predicted, mention_to_gold=gold for recall's inputs, and once with the arguments swapped for
precision) by the caller, mirroring coval's own convention.

MUC's known blind spot: a cluster of size 1 contributes 0 to both its numerator and
denominator (p += len(c) - 1 == 0), so MUC silently ignores singleton clusters entirely. If
many concept notes are legitimately unique (no duplicate anywhere in the corpus), MUC alone
will look deceptively good or bad independent of how those singletons are handled — read it
alongside B-cubed/CEAFe, which do credit singletons, not in isolation.
"""

from collections import Counter

import numpy as np
from scipy.optimize import linear_sum_assignment


def f1(p_num: float, p_den: float, r_num: float, r_den: float, beta: float = 1) -> float:
    p = 0 if p_den == 0 else p_num / float(p_den)
    r = 0 if r_den == 0 else r_num / float(r_den)
    return 0 if p + r == 0 else (1 + beta * beta) * p * r / (beta * beta * p + r)


def muc(clusters: list, mention_to_gold: dict) -> tuple[float, float]:
    tp, p = 0, 0
    for c in clusters:
        p += len(c) - 1
        tp += len(c)
        linked = set()
        for m in c:
            if m in mention_to_gold:
                linked.add(mention_to_gold[m])
            else:
                tp -= 1
        tp -= len(linked)
    return tp, p


def b_cubed(clusters: list, mention_to_gold: dict) -> tuple[float, float]:
    num, den = 0, 0
    for c in clusters:
        gold_counts = Counter()
        correct = 0
        for m in c:
            if m in mention_to_gold:
                gold_counts[mention_to_gold[m]] += 1
        for c2 in gold_counts:
            correct += gold_counts[c2] * gold_counts[c2]
        num += correct / float(len(c))
        den += len(c)
    return num, den


def _phi4(c1, c2) -> float:
    return 2 * len([m for m in c1 if m in c2]) / float(len(c1) + len(c2))


def ceafe(clusters: list, gold_clusters: list) -> tuple[float, float, float, float]:
    clusters = [c for c in clusters]
    scores = np.zeros((len(gold_clusters), len(clusters)))
    for i in range(len(gold_clusters)):
        for j in range(len(clusters)):
            scores[i, j] = _phi4(gold_clusters[i], clusters[j])
    row_ind, col_ind = linear_sum_assignment(-scores)
    similarity = scores[row_ind, col_ind].sum()
    return similarity, len(clusters), similarity, len(gold_clusters)
