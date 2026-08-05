import hashlib
import json


def compute_content_hash(
    concept_id: str,
    title: str,
    tags: list[str],
    source_doc_id: str,
    source_pages: list[int],
    body_text: str,
) -> str:
    payload = json.dumps(
        {
            "concept_id": concept_id,
            "title": title,
            "tags": tags,
            "source_doc_id": source_doc_id,
            "source_pages": source_pages,
            "body": body_text,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
