import hashlib
from pathlib import Path

_CHUNK_SIZE = 1024 * 1024


def content_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def doc_id_for(content_hash_value: str) -> str:
    return content_hash_value[:16]
