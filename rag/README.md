Purpose: answer a natural-language question, grounded in retrieved notes, with citations.

Files: 
- schema.py (Citation, RagAnswer),
- client.py (call_generation — qwen3.5:9b,
- structured {"answer": str} output),
- prompts.py (render_grounding_prompt — numbers sources, marks which came via graph expansion),
- parsing.py (validates the raw JSON),
- graph_context.py (expand_with_graph),
- pipeline.py (answer_question()).

Flow (answer_question(question, persist_dir, n_results=5) in pipeline.py):

1. vectorstore.search() — top-N semantically similar notes. Retrieval failure → status="error". Zero results → a canned "I don't know" answer, not an error.
2. expand_with_graph() (graph_context.py) — for every result with an entity_id, calls graphdb.queries.get_related_concepts() for up to 5 more concepts from graph-adjacent entities not already retrieved, fetched from Chroma by ID. Never raises — any Neo4j/Chroma failure degrades to the original results plus a graph_expansion_note string, never fails the whole answer.
Builds Citations for every result (original + graph-sourced), each flagged via_graph: bool.
3. render_grounding_prompt() builds the prompt — every source numbered [Source N], graph-sourced ones explicitly labeled as such so the LLM (and by extension the answer) can distinguish provenance; instructed to answer only from the given sources.
4. call_generation() → parse_answer() → RagAnswer. Citations are every retrieved note, not model-self-reported — so provenance stays correct even if generation itself fails (you still get citations back with status="error").
Run it:

```python
from pathlib import Path
from rag.pipeline import answer_question
answer = answer_question("What is a Langevin equation?", Path("output/vectorstore/chroma"))
print(answer.answer, answer.citations)
```
workflow:
```plaintext
                    answer_question()
                           │
                           ▼
                     User Question
                           │
                           ▼
                  ┌─────────────────┐
                  │   Vector Search │
                  │     search()    │
                  └────────┬────────┘
                           │
                     SearchResult[]
                           │
                  ┌────────▼────────┐
                  │  有沒有結果？    │
                  └───────┬─────────┘
                     No   │   Yes
                     │    │
                     ▼    ▼
                "I don't know"   expand_with_graph()
                                      │
                                      ▼
                              ┌─────────────────┐
                              │ Knowledge Graph │
                              │    Expansion    │
                              └────────┬────────┘
                                       │
                         ┌─────────────┴─────────────┐
                         │                           │
                  vector results              graph results
                         │                           │
                         └─────────────┬─────────────┘
                                       │
                                   combined
                                       │
                                       ▼
                                Create Citations
                                       │
                                       ▼
                            render_grounding_prompt()
                                       │
                                       ▼
                               call_generation()
                                       │
                                       ▼
                                  raw LLM output
                                       │
                                       ▼
                                 parse_answer()
                                       │
                                       ▼
                                  RagAnswer
```
