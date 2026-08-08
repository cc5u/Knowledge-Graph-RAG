import re

from pydantic import BaseModel, ValidationError, field_validator


class ConceptParseError(Exception):
    pass


# qwen3.5:9b occasionally echoes the whole body wrapped in a markdown code fence (a benign
# formatting artifact) rather than writing it as the intended fenceless content — auto-unwrap it.
_WRAPPING_FENCE_RE = re.compile(r"\A```[a-zA-Z0-9_-]*\r?\n(.*?)\r?\n```\s*\Z", re.DOTALL)
# concept note bodies are canonical markdown, not HTML — reject rather than silently write raw markup.
# Deliberately excludes single-letter tags (a/b/i/u): this content is math-heavy, and those
# letters collide with common variable names in unspaced inequality chains like "a<b>c".
_HTML_TAGS = (
    "div|span|p|br|img|table|tr|td|th|thead|tbody|ul|ol|li|h[1-6]|script|style|html|head|body|"
    "strong|em|code|pre|blockquote|section|article|nav|header|footer|iframe|svg|form|input|"
    "button|label|sub|sup|abbr"
)
_HTML_TAG_RE = re.compile(rf"</?(?:{_HTML_TAGS})(?:\s[^<>]*)?/?>", re.IGNORECASE)


class _RawConcept(BaseModel):
    title: str
    body: str
    tags: list[str]

    @field_validator("body")
    @classmethod
    def _sanitize_body(cls, body: str) -> str:
        match = _WRAPPING_FENCE_RE.match(body.strip())
        if match:
            body = match.group(1)
        if _HTML_TAG_RE.search(body):
            raise ValueError("body contains raw HTML, expected plain markdown")
        return body


class _RawConceptsResponse(BaseModel):
    concepts: list[_RawConcept]


def parse_concepts(raw_output: str) -> list[_RawConcept]:
    try:
        return _RawConceptsResponse.model_validate_json(raw_output).concepts
    except (ValidationError, ValueError) as e:
        raise ConceptParseError(str(e)) from e
