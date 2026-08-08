import ollama

MODEL = "nomic-embed-text"


def compute_embeddings(texts: list[str], embed_fn=None) -> list[list[float]]:
    if embed_fn is not None:
        return embed_fn(texts)
    return ollama.embed(model=MODEL, input=texts).embeddings
