from retrieval.rerank import rerank_relationships


def test_reranker_prefers_query_relevant_evidence() -> None:
    relationships = [
        {
            "source": "Course",
            "relation": "HAS_LOCATION",
            "target": "MP 102",
            "evidence": "The class is held in MP 102.",
            "pages": [3],
            "source_file": "lecture.pdf",
            "evidence_chunk_id": "chunk-1",
            "anchor_rank": 1,
            "graph_distance": 1,
        },
        {
            "source": "Course",
            "relation": "HAS_EMAIL",
            "target": "example@example.com",
            "evidence": "The email is example@example.com.",
            "pages": [3],
            "source_file": "lecture.pdf",
            "evidence_chunk_id": "chunk-1",
            "anchor_rank": 1,
            "graph_distance": 1,
        },
    ]
    ranked = rerank_relationships("Where is the class held?", relationships)
    assert ranked[0]["target"] == "MP 102"
    assert set(ranked[0]["score_components"]) == {
        "vector_rank",
        "graph_distance",
        "evidence_quality",
        "query_relevance",
    }
