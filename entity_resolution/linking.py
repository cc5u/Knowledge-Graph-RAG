from entity_resolution.schema import EntityRelation, PairJudgment


def build_relations(
    judgments: list[PairJudgment], concept_to_entity: dict[str, str]
) -> list[EntityRelation]:
    edges: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for j in judgments:
        if j.relation != "related" or j.error is not None:
            continue
        entity_a = concept_to_entity[j.concept_id_a]
        entity_b = concept_to_entity[j.concept_id_b]
        if entity_a == entity_b:
            continue  # already merged transitively elsewhere — redundant
        key = tuple(sorted((entity_a, entity_b)))
        edges.setdefault(key, []).append((j.concept_id_a, j.concept_id_b))

    return [
        EntityRelation(
            source_entity_id=key[0],
            target_entity_id=key[1],
            relation_type="related_to",
            evidence_concept_ids=evidence,
        )
        for key, evidence in sorted(edges.items())
    ]
