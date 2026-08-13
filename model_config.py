from __future__ import annotations

import os


GENERATION_MODEL = os.environ.get(
    "RAG_GENERATION_MODEL", "qwen3.5-9b-32k:latest"
)
JUDGE_MODEL = os.environ.get("RAG_JUDGE_MODEL", "gemma3:12b")
ANSWER_OPTIONS = {
    "temperature": 0,
    "seed": 42,
    "num_ctx": 32768,
    "num_predict": 2048,
}
