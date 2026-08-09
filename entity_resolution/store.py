from pathlib import Path

import chromadb

# A separate collection/persist dir from vectorstore/'s: that module embeds via Ollama's
# nomic-embed-text while this one embeds via Chroma's local DefaultEmbeddingFunction (MiniLM) —
# different dimensionality, so the two vector spaces can never share a collection.
_COLLECTION_NAME = "concept_embeddings"


def get_client(persist_dir: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(persist_dir))


def get_collection(client):
    # embedding_function=None: embeddings are always computed explicitly via
    # entity_resolution.embeddings.compute_embeddings and passed directly to upsert/query, so
    # Chroma never needs to auto-embed anything itself.
    return client.get_or_create_collection(name=_COLLECTION_NAME, embedding_function=None)
