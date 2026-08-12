import json
from datetime import datetime, timezone
from pathlib import Path

from graphdb.client import get_driver
from graphdb.schema import GraphRebuildResult, WriteOutcome


def _load_concept_content(extractor_dir: Path) -> dict[str, dict]:
    # reads output/extractor/*.json as plain JSON (a file contract, not a code dependency on
    # extractor/'s internals) — same pattern as vectorstore/pipeline.py's _load_entity_map.
    content: dict[str, dict] = {}
    for path in sorted(Path(extractor_dir).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        source_filename = data.get("source_filename", "")
        for section in data.get("sections", []):
            if section.get("status") != "ok":
                continue
            for concept in section.get("concepts", []):
                content[concept["concept_id"]] = {
                    "title": concept["title"],
                    "body": concept["body"],
                    "tags": concept["tags"],
                    "source_doc_id": concept["source_doc_id"],
                    "source_pages": concept["source_pages"],
                    "source_filename": source_filename,
                }
    return content


def _read_existing_entity_ids(session) -> set[str]:
    return {
        record["id"]
        for record in session.run("MATCH (e:Entity) RETURN e.entity_id AS id")
    }


def _read_existing_concept_ids(session) -> set[str]:
    return {
        record["id"]
        for record in session.run("MATCH (c:Concept) RETURN c.concept_id AS id")
    }


def _read_existing_relation_pairs(session) -> set[tuple[str, str]]:
    relationship_types = {
        record["relationship_type"]
        for record in session.run(
            "CALL db.relationshipTypes() YIELD relationshipType "
            "RETURN relationshipType AS relationship_type"
        )
    }
    if "RELATED_TO" not in relationship_types:
        return set()
    result = session.run(
        "MATCH (a:Entity)-[:RELATED_TO]->(b:Entity) RETURN a.entity_id AS source_id, b.entity_id AS target_id"
    )
    return {(record["source_id"], record["target_id"]) for record in result}


def _delete_stale(session, entities: list[dict], relations: list[dict]) -> None:
    # MERGE (used below for every write) is already an idempotent upsert, so the only thing a
    # rebuild needs to actively delete is whatever no longer exists in the new manifest — an
    # entity/concept/relation that's still present needs no write at all to stay correct, but a
    # removed one would linger forever without this. Diffing against Neo4j's current state
    # (rather than wiping everything first) requires stable entity_ids across runs to diff
    # against — see entity_resolution/clustering.py's _assign_entity_ids.
    new_entity_ids = {e["entity_id"] for e in entities}
    new_concept_ids = {cid for e in entities for cid in e.get("member_concept_ids", [])}
    new_relation_pairs = {
        (r["source_entity_id"], r["target_entity_id"]) for r in relations
    }

    stale_entity_ids = _read_existing_entity_ids(session) - new_entity_ids
    stale_concept_ids = _read_existing_concept_ids(session) - new_concept_ids
    stale_relation_pairs = _read_existing_relation_pairs(session) - new_relation_pairs

    session.run(
        "MATCH (e:Entity) WHERE e.entity_id IN $ids DETACH DELETE e",
        ids=sorted(stale_entity_ids),
    )
    session.run(
        "MATCH (c:Concept) WHERE c.concept_id IN $ids DETACH DELETE c",
        ids=sorted(stale_concept_ids),
    )
    for source_id, target_id in sorted(stale_relation_pairs):
        session.run(
            "MATCH (a:Entity {entity_id: $source_id})-[r:RELATED_TO]->(b:Entity {entity_id: $target_id}) "
            "DELETE r",
            source_id=source_id,
            target_id=target_id,
        )


def _ensure_constraints(session) -> None:
    session.run(
        "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE"
    )
    session.run(
        "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Concept) REQUIRE c.concept_id IS UNIQUE"
    )


def _write_entity(session, entity: dict) -> WriteOutcome:
    try:
        session.run(
            "MERGE (e:Entity {entity_id: $entity_id}) "
            "SET e.title = $title, e.tags = $tags, e.source_doc_ids = $source_doc_ids",
            entity_id=entity["entity_id"],
            title=entity["title"],
            tags=entity["tags"],
            source_doc_ids=entity["source_doc_ids"],
        )
        return WriteOutcome(id=entity["entity_id"], kind="entity")
    except Exception as e:
        return WriteOutcome(id=entity["entity_id"], kind="entity", error=str(e))


def _write_concept_membership(
    session, entity_id: str, concept_id: str, content: dict | None
) -> WriteOutcome:
    try:
        if content is None:
            # extractor output for this concept wasn't found (e.g. output/extractor/ was
            # partially cleared) — still link it, just without the enriched properties.
            session.run(
                "MERGE (c:Concept {concept_id: $concept_id}) "
                "WITH c MATCH (e:Entity {entity_id: $entity_id}) "
                "MERGE (c)-[:PART_OF]->(e)",
                concept_id=concept_id,
                entity_id=entity_id,
            )
        else:
            session.run(
                "MERGE (c:Concept {concept_id: $concept_id}) "
                "SET c.title = $title, c.body = $body, c.tags = $tags, "
                "c.source_doc_id = $source_doc_id, c.source_pages = $source_pages, "
                "c.source_filename = $source_filename "
                "WITH c MATCH (e:Entity {entity_id: $entity_id}) "
                "MERGE (c)-[:PART_OF]->(e)",
                concept_id=concept_id,
                entity_id=entity_id,
                title=content["title"],
                body=content["body"],
                tags=content["tags"],
                source_doc_id=content["source_doc_id"],
                source_pages=content["source_pages"],
                source_filename=content["source_filename"],
            )
        return WriteOutcome(id=concept_id, kind="concept_membership")
    except Exception as e:
        return WriteOutcome(id=concept_id, kind="concept_membership", error=str(e))


def _write_relation(session, relation: dict) -> WriteOutcome:
    rel_id = f"{relation['source_entity_id']}->{relation['target_entity_id']}"
    try:
        evidence = [f"{a}:{b}" for a, b in relation["evidence_concept_ids"]]
        session.run(
            "MATCH (a:Entity {entity_id: $source_id}), (b:Entity {entity_id: $target_id}) "
            "MERGE (a)-[r:RELATED_TO]->(b) SET r.evidence_concept_ids = $evidence",
            source_id=relation["source_entity_id"],
            target_id=relation["target_entity_id"],
            evidence=evidence,
        )
        return WriteOutcome(id=rel_id, kind="relation")
    except Exception as e:
        return WriteOutcome(id=rel_id, kind="relation", error=str(e))


def rebuild_graph(
    resolved_entities_path: Path, extractor_dir: Path, driver=None
) -> GraphRebuildResult:
    resolved_entities_path = Path(resolved_entities_path)

    # read + validate the manifest before touching any driver/session — a malformed manifest
    # must never open a DB connection at all.
    try:
        data = json.loads(resolved_entities_path.read_text(encoding="utf-8"))
        entities = data.get("entities", [])
        relations = data.get("relations", [])
    except (OSError, ValueError) as e:
        return GraphRebuildResult(
            generated_at=datetime.now(timezone.utc),
            status="error",
            error=f"could not read resolved entities manifest: {e}",
        )

    concept_content = _load_concept_content(extractor_dir)

    owns_driver = driver is None
    driver = driver or get_driver()
    entity_outcomes: list[WriteOutcome] = []
    concept_outcomes: list[WriteOutcome] = []
    relation_outcomes: list[WriteOutcome] = []
    try:
        with driver.session() as session:
            # runs even for an empty manifest — an emptied extractor output must empty the graph
            # too, per the source-of-truth rule (every existing entity/concept/relation is
            # "stale" when the new manifest has none).
            # Creating constraints first also registers the labels/property keys in a fresh
            # Neo4j database, preventing misleading "label does not exist" notifications from
            # the stale-state queries below.
            _ensure_constraints(session)
            _delete_stale(session, entities, relations)

            entity_outcomes = [_write_entity(session, e) for e in entities]
            concept_outcomes = [
                _write_concept_membership(
                    session, entity["entity_id"], cid, concept_content.get(cid)
                )
                for entity in entities
                for cid in entity.get("member_concept_ids", [])
            ]
            relation_outcomes = [_write_relation(session, r) for r in relations]
    finally:
        # a caller-injected driver is owned by the caller; only a default-constructed one is
        # closed here.
        if owns_driver:
            driver.close()

    return GraphRebuildResult(
        generated_at=datetime.now(timezone.utc),
        entity_count=len(entities),
        concept_count=len(concept_outcomes),
        relation_count=len(relations),
        entities_written=sum(1 for o in entity_outcomes if o.error is None),
        concepts_written=sum(1 for o in concept_outcomes if o.error is None),
        relations_written=sum(1 for o in relation_outcomes if o.error is None),
        outcomes=[*entity_outcomes, *concept_outcomes, *relation_outcomes],
        status="ok",
    )
