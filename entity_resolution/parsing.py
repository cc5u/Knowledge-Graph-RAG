from pydantic import BaseModel, ValidationError

from entity_resolution.schema import Relation


class JudgmentParseError(Exception):
    pass


class _RawJudgment(BaseModel):
    relation: Relation
    reason: str


def parse_judgment(raw_output: str) -> _RawJudgment:
    try:
        return _RawJudgment.model_validate_json(raw_output)
    except (ValidationError, ValueError) as e:
        raise JudgmentParseError(str(e)) from e
