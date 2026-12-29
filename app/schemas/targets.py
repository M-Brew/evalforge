from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.adapters.target_config import HttpTarget


class TargetTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    dataset_version_id: UUID

    # The example to send. Default: the version's first example.
    example_id: UUID | None = None

    target: HttpTarget


class TargetTestRead(BaseModel):
    """
    What one call to the endpoint returned, as an experiment would
    read it. ok is false if the call or reading the response
    failed; error says why.
    """

    ok: bool
    example_id: UUID
    external_id: str | None
    latency_ms: int | None = None
    answer: str | None = None
    contexts: list[dict[str, Any]] = []
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None
    error: str | None = None
    # The start of the response, when it arrived but the response
    # mapping could not read it: to see where the values are.
    response_excerpt: str | None = None
