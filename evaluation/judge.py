from __future__ import annotations

from typing import Any

from ollama import Client
from pydantic import BaseModel, ConfigDict, Field

from model_config import JUDGE_MODEL


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accuracy: float = Field(ge=0, le=1)
    faithfulness: float = Field(ge=0, le=1)
    rationale: str


JUDGE_PROMPT = """Evaluate an answer using only the reference answer and retrieved
context. Accuracy measures whether it correctly answers the question.
Faithfulness measures whether its factual claims are supported by the retrieved
context and valid citations. Do not reward plausible outside knowledge. Return
strict JSON matching the schema."""


def judge_answer(
    question: dict[str, Any],
    result: dict[str, Any],
    model: str = JUDGE_MODEL,
    host: str = "http://localhost:11434",
) -> dict[str, Any]:
    client = Client(host=host)
    response = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": JUDGE_PROMPT},
            {
                "role": "user",
                "content": (
                    f"QUESTION:\n{question['question']}\n\n"
                    f"REFERENCE ANSWER:\n{question['reference_answer']}\n\n"
                    f"GENERATED ANSWER:\n{result['answer']}\n\n"
                    f"CITATIONS:\n{result['citations']}\n\n"
                    f"RETRIEVED CONTEXT:\n{result['context']['text']}"
                ),
            },
        ],
        format=Judgment.model_json_schema(),
        think=False,
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 512},
    )
    return Judgment.model_validate_json(response.message.content).model_dump()
