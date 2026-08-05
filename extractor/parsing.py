from pydantic import BaseModel, ValidationError


class ConceptParseError(Exception):
    pass


class _RawConcept(BaseModel):
    title: str
    body: str
    tags: list[str]


class _RawConceptsResponse(BaseModel):
    concepts: list[_RawConcept]


def parse_concepts(raw_output: str) -> list[_RawConcept]:
    try:
        return _RawConceptsResponse.model_validate_json(raw_output).concepts
    except (ValidationError, ValueError) as e:
        raise ConceptParseError(str(e)) from e
