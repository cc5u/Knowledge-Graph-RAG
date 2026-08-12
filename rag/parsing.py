from pydantic import BaseModel, Field, ValidationError


class AnswerParseError(Exception):
    pass


class _AnswerPayload(BaseModel):
    answer: str
    used_source_ids: list[str] = Field(default_factory=list)


def parse_answer(raw_output: str) -> _AnswerPayload:
    try:
        return _AnswerPayload.model_validate_json(raw_output)
    except (ValidationError, ValueError) as e:
        raise AnswerParseError(str(e)) from e
