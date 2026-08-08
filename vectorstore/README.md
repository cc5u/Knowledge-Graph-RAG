vectorstore/
Purpose: sync a Chroma collection of note embeddings for semantic search, and serve as rag/'s retrieval backend.

Files: 
 - schema.py (VectorstoreResult, SearchResult), 
 - store.py (get_client, get_collection — collection name "concept_notes"), 
 - embeddings.py (Ollama nomic-embed-text, 768-dim, 8192-token context — deliberately different from entity_resolution/'s MiniLM, independent choices for independent purposes), 
 - pipeline.py (rebuild_vectorstore(), search(), get_by_concept_ids()).

Flow (rebuild_vectorstore(extractor_dir, persist_dir, entity_resolution_manifest_path=None) in pipeline.py):

Load concepts via the same extractor.loader.load_concepts() entity_resolution uses.
Load an optional concept_id -> entity_id map from resolved_entities.json (best-effort enrichment, never a hard dependency — a missing/absent path just means no entity_id in the metadata).
Diff against what's already indexed rather than wiping and re-embedding everything: for each note, compare its generated_content_hash against what's stored. Unchanged → skip entirely. Content unchanged but entity_id moved (re-clustering) → cheap metadata-only refresh reusing the existing embedding vector, no model call. Otherwise → real compute_embeddings() call + upsert. Notes no longer in the extractor output get collection.delete(ids=stale_ids)'d. This matters because unlike graphdb's cheap Neo4j writes, an embedding call is real model inference — re-paying it for every unchanged note on every run is genuine waste.
Returns VectorstoreResult with note_count, indexed_count (total now correctly present), reembedded_count (how many actually triggered a model call — the number to watch to confirm the optimization is working), failed_concept_ids.
Read side: search(query, persist_dir, n_results) — embeds the query, collection.query()s nearest neighbors. get_by_concept_ids(concept_ids, persist_dir) — fetch-by-ID, no ranking (distance=None), used by rag/'s graph expansion.

Run it:

```python
from pathlib import Path
from vectorstore.pipeline import rebuild_vectorstore
rebuild_vectorstore(
    Path("output/extractor"), Path("output/vectorstore/chroma"),
    entity_resolution_manifest_path=Path("output/entity_resolution/resolved_entities.json"),
)
```
Needs Ollama running nomic-embed-text (pull it once: ollama pull nomic-embed-text).
