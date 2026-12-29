from typing import Any, Literal

from pydantic import BaseModel


class EvaluatorOptionRead(BaseModel):
    name: str

    # "number", "integer", "boolean", "string" or "string_list".
    type: Literal["number", "integer", "boolean", "string", "string_list"]

    default: Any = None
    minimum: float | None = None
    maximum: float | None = None


class EvaluatorRead(BaseModel):
    name: str
    category: Literal["reference", "generation", "retrieval"]
    description: str

    # False for evaluators that only look at the retrieved
    # passages: the only ones a retrieval-mode endpoint can use.
    needs_output: bool

    # Needs the judge model (JUDGE_MODEL on the server).
    needs_judge: bool

    # Usable on this server: false for judge evaluators when no
    # judge model is configured.
    available: bool

    # Dataset fields every example needs.
    requirements: list[str]

    options: list[EvaluatorOptionRead]


class EvaluatorListRead(BaseModel):
    judge_configured: bool
    evaluators: list[EvaluatorRead]
