from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: str
    output: str

    reference: str | None = None
    context: str | None = None

    metadata: dict[str, Any] = Field(
        default_factory=dict
    )


class EvaluationOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluator_name: str

    score: float | None = None
    passed: bool | None = None

    explanation: str

    details: dict[str, Any] = Field(
        default_factory=dict
    )