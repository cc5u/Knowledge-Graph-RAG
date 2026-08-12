import os

import ollama

MODEL = os.environ.get("RAG_GENERATION_MODEL", "qwen3.5:9b")

_ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "used_source_ids": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["answer", "used_source_ids"],
}


def call_generation(prompt: str) -> str:
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        format=_ANSWER_SCHEMA,
        # qwen3.5:9b's reasoning mode can burn the whole generation budget on <thinking>
        # before ever writing a response — see extractor/client.py for the same fix.
        think=False,
        options={"num_predict": 1536},
    )
    return response["message"]["content"]
