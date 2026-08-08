from graphdb.client import get_driver


def get_related_concepts(
    entity_ids: list[str], exclude_concept_ids: list[str], limit: int = 5, driver=None
) -> list[tuple[str, str]]:
    """Returns (entity_id, concept_id) pairs: concepts belonging to entities that are 1-hop
    RELATED_TO any of the given seed entity_ids, excluding concepts already known. Does not
    catch/degrade on failure — callers wanting graceful degradation (e.g. rag/graph_context.py)
    are responsible for that; this function surfaces real errors."""
    if not entity_ids:
        return []

    owns_driver = driver is None
    driver = driver or get_driver()
    try:
        with driver.session() as session:
            result = session.run(
                "MATCH (seed:Entity)-[:RELATED_TO]-(related:Entity) "
                "WHERE seed.entity_id IN $entity_ids AND NOT related.entity_id IN $entity_ids "
                "MATCH (related)<-[:PART_OF]-(c:Concept) "
                "WHERE NOT c.concept_id IN $exclude_concept_ids "
                "RETURN DISTINCT related.entity_id AS entity_id, c.concept_id AS concept_id "
                "ORDER BY entity_id, concept_id LIMIT $limit",
                entity_ids=entity_ids,
                exclude_concept_ids=exclude_concept_ids,
                limit=limit,
            )
            return [(record["entity_id"], record["concept_id"]) for record in result]
    finally:
        if owns_driver:
            driver.close()
