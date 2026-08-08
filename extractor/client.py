import os

import ollama

MODEL = os.environ.get("RAG_GENERATION_MODEL", "qwen3.5:9b")

_CONCEPTS_SCHEMA = {
    "type": "object",
    "properties": {
        "concepts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "body", "tags"],
            },
        }
    },
    "required": ["concepts"],
}


def call_text(prompt: str) -> str:
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        format=_CONCEPTS_SCHEMA,
        # qwen3.5:9b's reasoning mode can burn the whole generation budget on <thinking>
        # before ever writing a response, leaving message.content empty/truncated for
        # sparse sections that don't need deliberation. Disable it and give the JSON answer
        # itself plenty of room.
        think=False,
        options={"num_predict": 4096},
    )
    return response["message"]["content"]


def call_vision(prompt: str, image_path: str) -> str:
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": prompt, "images": [image_path]}],
        think=False,
        options={"num_predict": 1024},
    )
    return response["message"]["content"]
