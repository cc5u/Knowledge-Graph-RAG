import os

import ollama

MODEL = os.environ.get("RAG_GENERATION_MODEL", "qwen3.5:9b")

_JUDGMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "relation": {"type": "string", "enum": ["same_entity", "related", "unrelated"]},
        "reason": {"type": "string"},
    },
    "required": ["relation", "reason"],
}


def call_judgment(prompt: str) -> str:
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        format=_JUDGMENT_SCHEMA,
        # qwen3.5:9b's reasoning mode can burn the whole generation budget on <thinking>
        # before ever writing a response, leaving message.content empty/truncated — see
        # extractor/client.py for the same fix applied there.
        think=False,
        options={"num_predict": 512},
    )
    return response["message"]["content"]
