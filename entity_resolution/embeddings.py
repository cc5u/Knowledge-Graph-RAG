import math

from chromadb.utils import embedding_functions

_embedding_function = None


def default_embed_fn():
    global _embedding_function
    if _embedding_function is None:
        _embedding_function = embedding_functions.DefaultEmbeddingFunction()
    return _embedding_function


def compute_embeddings(texts: list[str], embed_fn=None) -> list[list[float]]:
    return (embed_fn or default_embed_fn())(texts)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0
