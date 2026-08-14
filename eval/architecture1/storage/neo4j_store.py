from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from neo4j import GraphDatabase, RoutingControl


CONSTRAINTS = (
    "CREATE CONSTRAINT data_source_id IF NOT EXISTS "
    "FOR (source:DataSource) REQUIRE source.id IS UNIQUE",
    "CREATE CONSTRAINT document_id IF NOT EXISTS "
    "FOR (document:Document) REQUIRE document.id IS UNIQUE",
    "CREATE CONSTRAINT note_id IF NOT EXISTS "
    "FOR (note:Note) REQUIRE note.id IS UNIQUE",
    "CREATE CONSTRAINT chunk_id IF NOT EXISTS "
    "FOR (chunk:Chunk) REQUIRE chunk.id IS UNIQUE",
    "CREATE CONSTRAINT retrieval_segment_id IF NOT EXISTS "
    "FOR (segment:RetrievalSegment) REQUIRE segment.id IS UNIQUE",
    "CREATE CONSTRAINT entity_id IF NOT EXISTS "
    "FOR (entity:Entity) REQUIRE entity.id IS UNIQUE",
)


NODE_INSERT_QUERY = """
UNWIND $records AS record
MERGE (document:Document {id: record.document_id})
SET document.source_file = record.source_file
MERGE (chunk:Chunk:RetrievalSegment {id: record.chunk_id})
SET chunk.document_id = record.document_id,
    chunk.parent_note_id = coalesce(record.parent_note_id, chunk.parent_note_id),
    chunk.source_file = record.source_file,
    chunk.pages = record.pages,
    chunk.section_path = record.section_path,
    chunk.extraction_model = record.model
WITH record, document, chunk
OPTIONAL MATCH (note:Note {
    document_id: record.document_id,
    parent_note_id: record.parent_note_id
})
FOREACH (_ IN CASE WHEN note IS NULL THEN [] ELSE [1] END |
    MERGE (note)-[:HAS_SEGMENT]->(chunk)
)
WITH record, chunk
UNWIND record.entities AS entity
MERGE (node:Entity {id: entity.id})
SET node.name = entity.name,
    node.normalized_name = entity.normalized_name,
    node.type = entity.type,
    node.aliases = coalesce(entity.aliases, []),
    node.description = CASE
        WHEN entity.description <> '' THEN entity.description
        ELSE coalesce(node.description, '')
    END
MERGE (chunk)-[mention:MENTIONS]->(node)
SET mention.pages = record.pages,
    mention.section_path = record.section_path
"""


NOTE_INSERT_QUERY = """
UNWIND $records AS record
MERGE (source:DataSource {id: record.source_id})
SET source.name = record.source_file,
    source.source_file = record.source_file,
    source.type = 'PDF'
MERGE (document:Document {id: record.document_id})
SET document.source_file = record.source_file
MERGE (source)-[:HAS_DOCUMENT]->(document)
MERGE (note:Note {id: record.id})
SET note.parent_note_id = record.parent_note_id,
    note.document_id = record.document_id,
    note.source_id = record.source_id,
    note.source_file = record.source_file,
    note.sequence = record.sequence,
    note.title = record.content.title,
    note.summary = record.content.summary,
    note.pages = record.pages,
    note.section_path = record.section_path,
    note.segment_ids = record.segment_ids,
    note.source_content_hash = record.source_content_hash,
    note.generation_model = record.model,
    note.content_json = record.content_json
MERGE (document)-[:CONTAINS]->(note)
WITH record, note
UNWIND record.segment_ids AS segment_id
MERGE (segment:Chunk:RetrievalSegment {id: segment_id})
SET segment.document_id = record.document_id,
    segment.parent_note_id = record.parent_note_id,
    segment.source_file = record.source_file
MERGE (note)-[:HAS_SEGMENT]->(segment)
"""


NEXT_NOTE_QUERY = """
UNWIND $pairs AS pair
MATCH (current:Note {id: pair.current_id})
MATCH (next:Note {id: pair.next_id})
MERGE (current)-[:NEXT]->(next)
"""


RELATIONSHIP_INSERT_QUERY = """
UNWIND $records AS record
UNWIND record.relationships AS relationship
MATCH (source:Entity {id: relationship.source_id})
MATCH (target:Entity {id: relationship.target_id})
MERGE (source)-[edge:RELATED {
    relation: relationship.relation,
    chunk_id: record.chunk_id,
    source_id: relationship.source_id,
    target_id: relationship.target_id
}]->(target)
SET edge.evidence = relationship.evidence,
    edge.source_file = record.source_file,
    edge.pages = record.pages,
    edge.section_path = record.section_path,
    edge.extraction_model = record.model
"""


ANCHOR_QUERY = """
UNWIND range(0, size($chunk_ids) - 1) AS vector_rank
WITH vector_rank, $chunk_ids[vector_rank] AS chunk_id
MATCH (chunk:Chunk)-[:MENTIONS]->(entity:Entity)
WHERE chunk.id = chunk_id
RETURN DISTINCT vector_rank + 1 AS vector_rank,
       chunk.id AS chunk_id,
       entity.id AS id,
       entity.name AS name,
       entity.type AS type,
       entity.description AS description
ORDER BY vector_rank, name
"""


def load_extraction_records(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        1,
    ):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSONL at {path}:{line_number}") from exc

        required = {
            "chunk_id",
            "document_id",
            "source_file",
            "entities",
            "relationships",
        }
        missing = required.difference(record)
        if missing:
            raise ValueError(
                f"Missing fields at {path}:{line_number}: "
                f"{', '.join(sorted(missing))}"
            )
        records.append(record)
    return records


def _batched(values: list[Any], batch_size: int) -> Iterable[list[Any]]:
    for start in range(0, len(values), batch_size):
        yield values[start : start + batch_size]


def _records_to_dicts(records: Any) -> list[dict[str, Any]]:
    return [dict(record) for record in records]


class Neo4jStore:
    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        database: str = "neo4j",
    ) -> None:
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.database = database

    def __enter__(self) -> "Neo4jStore":
        self.verify_connectivity()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.driver.close()

    def verify_connectivity(self) -> None:
        self.driver.verify_connectivity()

    def initialize_schema(self) -> None:
        for query in CONSTRAINTS:
            self.driver.execute_query(query, database_=self.database)

    def insert_records(
        self,
        records: list[dict[str, Any]],
        batch_size: int = 100,
    ) -> dict[str, int]:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")

        self.initialize_schema()
        for batch in _batched(records, batch_size):
            parameters = {"records": batch}
            self.driver.execute_query(
                NODE_INSERT_QUERY,
                parameters_=parameters,
                database_=self.database,
            )
            self.driver.execute_query(
                RELATIONSHIP_INSERT_QUERY,
                parameters_=parameters,
                database_=self.database,
            )
        return self.stats()

    def insert_generated_notes(
        self,
        records: list[dict[str, Any]],
        batch_size: int = 100,
    ) -> dict[str, int]:
        """Upsert generated notes and their ordered retrieval segments."""

        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if not records:
            return self.stats()

        self.initialize_schema()
        prepared = [
            {
                **record,
                "content_json": json.dumps(
                    record["content"],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
            }
            for record in records
        ]
        for batch in _batched(prepared, batch_size):
            self.driver.execute_query(
                NOTE_INSERT_QUERY,
                records=batch,
                database_=self.database,
            )

        document_ids = sorted({record["document_id"] for record in records})
        self.driver.execute_query(
            "MATCH (current:Note)-[edge:NEXT]->(:Note) "
            "WHERE current.document_id IN $document_ids DELETE edge",
            document_ids=document_ids,
            database_=self.database,
        )
        pairs = []
        for document_id in document_ids:
            ordered = sorted(
                (
                    record
                    for record in records
                    if record["document_id"] == document_id
                ),
                key=lambda record: (record["sequence"], record["id"]),
            )
            pairs.extend(
                {
                    "current_id": current["id"],
                    "next_id": following["id"],
                }
                for current, following in zip(ordered, ordered[1:])
            )
        if pairs:
            self.driver.execute_query(
                NEXT_NOTE_QUERY,
                pairs=pairs,
                database_=self.database,
            )
        return self.stats()

    def replace_documents(self, document_ids: list[str]) -> None:
        """Remove selected indexed documents and graph facts before a clean upsert."""

        if not document_ids:
            return
        chunk_records, _, _ = self.driver.execute_query(
            """
            MATCH (chunk:Chunk)
            WHERE chunk.document_id IN $document_ids
            RETURN collect(DISTINCT chunk.id) AS chunk_ids
            """,
            document_ids=document_ids,
            database_=self.database,
        )
        chunk_ids = list(chunk_records[0]["chunk_ids"]) if chunk_records else []
        if chunk_ids:
            self.driver.execute_query(
                "MATCH ()-[edge:RELATED]->() "
                "WHERE edge.chunk_id IN $chunk_ids DELETE edge",
                chunk_ids=chunk_ids,
                database_=self.database,
            )
            self.driver.execute_query(
                "MATCH (chunk:Chunk) WHERE chunk.id IN $chunk_ids DETACH DELETE chunk",
                chunk_ids=chunk_ids,
                database_=self.database,
            )
        self.driver.execute_query(
            "MATCH (note:Note) WHERE note.document_id IN $document_ids "
            "DETACH DELETE note",
            document_ids=document_ids,
            database_=self.database,
        )
        self.driver.execute_query(
            "MATCH (document:Document) WHERE document.id IN $document_ids "
            "DETACH DELETE document",
            document_ids=document_ids,
            database_=self.database,
        )
        self.driver.execute_query(
            "MATCH (entity:Entity) "
            "WHERE NOT (entity)<-[:MENTIONS]-() AND NOT (entity)-[:RELATED]-() "
            "DELETE entity",
            database_=self.database,
        )
        self.driver.execute_query(
            "MATCH (source:DataSource) WHERE NOT (source)-[:HAS_DOCUMENT]->() "
            "DELETE source",
            database_=self.database,
        )

    def stats(self) -> dict[str, int]:
        records, _, _ = self.driver.execute_query(
            """
            CALL () {
                MATCH (source:DataSource)
                RETURN count(source) AS data_sources
            }
            CALL () {
                MATCH (document:Document)
                RETURN count(document) AS documents
            }
            CALL () { MATCH (note:Note) RETURN count(note) AS notes }
            CALL () {
                MATCH (segment:RetrievalSegment)
                RETURN count(segment) AS retrieval_segments
            }
            CALL () { MATCH (entity:Entity) RETURN count(entity) AS entities }
            CALL () {
                MATCH ()-[relationship:RELATED]->()
                RETURN count(relationship) AS relationships
            }
            RETURN data_sources, documents, notes, retrieval_segments,
                   entities, relationships
            """,
            database_=self.database,
            routing_=RoutingControl.READ,
        )
        if not records:
            return {
                "data_sources": 0,
                "documents": 0,
                "notes": 0,
                "retrieval_segments": 0,
                "entities": 0,
                "relationships": 0,
            }
        return dict(records[0])

    def fetch_neighborhood(
        self,
        chunk_ids: list[str],
        hops: int = 1,
        relationship_limit: int = 100,
    ) -> dict[str, list[dict[str, Any]]]:
        if hops not in (1, 2):
            raise ValueError("hops must be 1 or 2")
        if relationship_limit < 1:
            raise ValueError("relationship_limit must be positive")
        if not chunk_ids:
            return {"anchor_entities": [], "relationships": []}

        anchors, _, _ = self.driver.execute_query(
            ANCHOR_QUERY,
            chunk_ids=chunk_ids,
            database_=self.database,
            routing_=RoutingControl.READ,
        )
        relationship_query = f"""
        UNWIND range(0, size($chunk_ids) - 1) AS vector_rank
        WITH vector_rank, $chunk_ids[vector_rank] AS anchor_chunk_id
        MATCH (anchor:Chunk)-[:MENTIONS]->(seed:Entity)
        WHERE anchor.id = anchor_chunk_id
        MATCH path = (seed)-[:RELATED*1..{hops}]-(neighbor:Entity)
        UNWIND relationships(path) AS edge
        WITH edge,
             min(vector_rank) + 1 AS anchor_rank,
             min(length(path)) AS graph_distance,
             startNode(edge) AS source,
             endNode(edge) AS target
        RETURN anchor_rank,
               graph_distance,
               source.id AS source_id,
               source.name AS source,
               source.type AS source_type,
               edge.relation AS relation,
               target.id AS target_id,
               target.name AS target,
               target.type AS target_type,
               edge.evidence AS evidence,
               edge.chunk_id AS evidence_chunk_id,
               edge.source_file AS source_file,
               edge.pages AS pages,
               edge.section_path AS section_path,
               edge.chunk_id IN $chunk_ids AS evidence_in_vector_hits,
               head([
                   index IN range(0, size($chunk_ids) - 1)
                   WHERE $chunk_ids[index] = edge.chunk_id
                   | index + 1
               ]) AS evidence_rank
        ORDER BY evidence_in_vector_hits DESC,
                 evidence_rank,
                 graph_distance,
                 anchor_rank,
                 source,
                 relation,
                 target
        LIMIT $relationship_limit
        """
        relationships, _, _ = self.driver.execute_query(
            relationship_query,
            chunk_ids=chunk_ids,
            relationship_limit=relationship_limit,
            database_=self.database,
            routing_=RoutingControl.READ,
        )
        return {
            "anchor_entities": _records_to_dicts(anchors),
            "relationships": _records_to_dicts(relationships),
        }
