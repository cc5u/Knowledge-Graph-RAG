from pathlib import Path

import chromadb

_COLLECTION_NAME = "concept_notes"


def get_client(persist_dir: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(persist_dir))


def get_collection(client):
    # embedding_function=None: embeddings are always computed explicitly via
    # vectorstore.embeddings.compute_embeddings and passed directly to upsert/query, so Chroma
    # never needs to auto-embed anything itself.
    return client.get_or_create_collection(name=_COLLECTION_NAME, embedding_function=None)
