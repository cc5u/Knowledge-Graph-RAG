# Neo4j Browser quick guide

Open `http://localhost:7474/browser/` and connect with the local `neo4j` user.
Enter Cypher in the editor at the top and press the triangular **Run** button.

## Why a graph can show nodes without edges

Neo4j Browser draws only the objects returned by the query. This query returns
chunks but does not request any relationships:

```cypher
MATCH (chunk:Chunk)
RETURN chunk
LIMIT 25;
```

Return a relationship or a complete path to draw edges:

```cypher
MATCH path = (document:Document)-[:CONTAINS]->(chunk:Chunk)
RETURN path
LIMIT 50;
```

## Useful project queries

### Explore the document provenance graph

```cypher
MATCH path = (document:Document)-[:CONTAINS]->(chunk:Chunk)-[:MENTIONS]->(entity:Entity)
WHERE document.source_file STARTS WITH 'CH1_'
RETURN path
LIMIT 100;
```

### Explore a concept neighborhood

```cypher
MATCH path = (entity:Entity)-[:RELATED]-(neighbor:Entity)
WHERE toLower(entity.name) CONTAINS 'transformer'
RETURN path
LIMIT 50;
```

### Read relationship meaning and evidence as a table

```cypher
MATCH (source:Entity)-[relationship:RELATED]->(target:Entity)
WHERE relationship.source_file STARTS WITH 'CH1_'
RETURN source.name AS source,
       relationship.relation AS relation,
       target.name AS target,
       relationship.evidence AS evidence,
       relationship.source_file AS file,
       relationship.pages AS pages
LIMIT 50;
```

### Count nodes by label

```cypher
MATCH (node)
UNWIND labels(node) AS label
RETURN label, count(*) AS count
ORDER BY count DESC;
```

### Count relationships by type

```cypher
MATCH ()-[relationship]->()
RETURN type(relationship) AS type, count(*) AS count
ORDER BY count DESC;
```

## Browser controls

- Select **Graph**, **Table**, or **Raw** in a result frame to change the view.
- Click a node or edge to inspect all its properties in the details panel.
- In graph results, use **Zoom to fit** after running a query.
- Click a label such as `Entity` in the result legend to adjust its color, size,
  or caption. Use `name` as the Entity caption and `relation` as the RELATED
  relationship caption.
- Keep `LIMIT` between roughly 25 and 100 while learning the interface. Returning
  the whole graph at once quickly becomes unreadable.

The semantic relationship is stored in `relationship.relation`, while the physical
Neo4j relationship type is `RELATED`. Provenance edges use the physical types
`CONTAINS` and `MENTIONS`.
