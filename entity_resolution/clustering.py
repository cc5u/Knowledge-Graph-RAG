"""Clustering is transitive via union-find: if pair (A,B) and pair (B,C) are each independently
judged same_entity, A and C merge into one cluster even though A and C were never directly
compared. Left unchecked, this over-merges badly at scale — a live run on the real vault chained
26 of 58 notes from one document into a single entity.

To guard against the worst case, a same_entity edge is only applied if doing so would NOT
contradict an existing direct judgment: before merging cluster A into cluster B, every pair
(x in A, y in B) that was directly judged is checked, and the merge is rejected if any such pair
was judged "related" or "unrelated" (both explicitly mean "not the same entity"). This stops a
same_entity chain from silently overriding an explicit contradiction elsewhere in the graph.

This does not eliminate transitive over-merging entirely — two notes that were never directly
compared (never a candidate pair at all) have no judgment to contradict a merge, so they can
still end up in one cluster purely via a chain of intermediate same_entity links. That residual
gap is accepted as a v1 limitation; the fix here targets the specific failure mode observed in
practice (a same_entity chain overriding a *known* contradiction), not full clique verification
(which would require re-judging every pair within every candidate cluster).
"""

import hashlib
from typing import Iterable

from entity_resolution.schema import PairJudgment, ResolvedEntity
from notes.formatting import ParsedNote

_CONTRADICTING_RELATIONS = {"related", "unrelated"}


class _UnionFind:
    def __init__(self, ids: Iterable[str]):
        self._parent = {i: i for i in ids}

    def find(self, x: str) -> str:
        while self._parent[x] != x:
            self._parent[x] = self._parent[self._parent[x]]
            x = self._parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[ra] = rb


def _hash_entity_id(members: list[str]) -> str:
    return f"entity-{hashlib.sha256('|'.join(members).encode()).hexdigest()[:16]}"


def _assign_entity_ids(
    clusters: list[list[str]], previous_entities: list[ResolvedEntity] | None
) -> dict[tuple[str, ...], str]:
    """Maps each new cluster (as a sorted-members tuple) to its entity_id. A fresh hash of the
    cluster's members changes completely the moment membership changes by even one note, which
    defeats any consumer (e.g. an incremental graph sync) that wants to diff entities across
    runs. Instead, reuse a previous entity's id when a new cluster is its clearest successor —
    the new cluster it overlaps most with by shared-member count — so ids stay stable as notes
    are added or removed. Clusters that aren't the clearest successor of any previous entity
    (brand new clusters, or the "losing" side of a split) fall back to a fresh hash-derived id.
    This is a deterministic greedy match, not a global optimum — same scope precedent as this
    module's own documented v1 limitation on transitive-merge cliques above."""
    cluster_keys = [tuple(sorted(c)) for c in clusters]
    if not previous_entities:
        return {key: _hash_entity_id(list(key)) for key in cluster_keys}

    prev_members_by_id = {e.entity_id: set(e.member_concept_ids) for e in previous_entities}

    def _overlap(members: set[str], prev_id: str) -> int:
        return len(members & prev_members_by_id[prev_id])

    # Round 1: each cluster nominates the previous entity it overlaps most with (ties -> the
    # lexicographically smallest previous id).
    nomination_for_cluster: dict[tuple[str, ...], str] = {}
    for key in cluster_keys:
        members = set(key)
        touched = [pid for pid, prev_members in prev_members_by_id.items() if members & prev_members]
        if touched:
            nomination_for_cluster[key] = min(touched, key=lambda pid: (-_overlap(members, pid), pid))

    # Round 2: each previous entity is awarded to whichever nominating cluster overlaps it most
    # (ties -> the lexicographically smallest cluster key); every other cluster — including any
    # cluster with no nomination at all — falls back to a fresh id below.
    nominees_by_prev: dict[str, list[tuple[str, ...]]] = {}
    for key, prev_id in nomination_for_cluster.items():
        nominees_by_prev.setdefault(prev_id, []).append(key)

    winner_prev_for_cluster: dict[tuple[str, ...], str] = {}
    for prev_id, nominee_keys in nominees_by_prev.items():
        winner = min(nominee_keys, key=lambda key: (-_overlap(set(key), prev_id), key))
        winner_prev_for_cluster[winner] = prev_id

    return {
        key: winner_prev_for_cluster.get(key) or _hash_entity_id(list(key)) for key in cluster_keys
    }


def build_entities(
    notes: list[ParsedNote],
    judgments: list[PairJudgment],
    previous_entities: list[ResolvedEntity] | None = None,
) -> tuple[list[ResolvedEntity], dict[str, str]]:
    judgment_by_pair: dict[tuple[str, str], str] = {}
    for j in judgments:
        if j.error is None:
            judgment_by_pair[tuple(sorted((j.concept_id_a, j.concept_id_b)))] = j.relation

    uf = _UnionFind(n.concept_id for n in notes)
    cluster_members: dict[str, set[str]] = {n.concept_id: {n.concept_id} for n in notes}

    same_entity_edges = sorted(
        (j.concept_id_a, j.concept_id_b)
        for j in judgments
        if j.relation == "same_entity" and j.error is None
    )
    for a, b in same_entity_edges:
        root_a, root_b = uf.find(a), uf.find(b)
        if root_a == root_b:
            continue

        members_a, members_b = cluster_members[root_a], cluster_members[root_b]
        contradicted = any(
            judgment_by_pair.get(tuple(sorted((x, y)))) in _CONTRADICTING_RELATIONS
            for x in members_a
            for y in members_b
        )
        if contradicted:
            continue

        uf.union(a, b)
        new_root = uf.find(a)
        stale_root = root_b if new_root == root_a else root_a
        cluster_members[new_root] = members_a | members_b
        if stale_root != new_root:
            del cluster_members[stale_root]

    notes_by_id = {n.concept_id: n for n in notes}
    clusters: dict[str, list[str]] = {}
    for n in notes:
        clusters.setdefault(uf.find(n.concept_id), []).append(n.concept_id)

    cluster_member_lists = [sorted(members) for members in clusters.values()]
    entity_id_by_cluster = _assign_entity_ids(cluster_member_lists, previous_entities)

    entities: list[ResolvedEntity] = []
    concept_to_entity: dict[str, str] = {}
    for members in cluster_member_lists:
        entity_id = entity_id_by_cluster[tuple(members)]
        canonical = notes_by_id[members[0]]
        tags = list(dict.fromkeys(t for cid in members for t in notes_by_id[cid].tags))
        entity = ResolvedEntity(
            entity_id=entity_id,
            title=canonical.title,
            tags=tags,
            member_concept_ids=members,
            source_doc_ids=sorted({notes_by_id[cid].source_doc_id for cid in members}),
        )
        entities.append(entity)
        for cid in members:
            concept_to_entity[cid] = entity_id

    return sorted(entities, key=lambda e: e.entity_id), concept_to_entity
