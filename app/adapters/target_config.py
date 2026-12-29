"""
The configuration of an endpoint target: stored on the experiment
as target_config, and used by HttpTargetAdapter.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.adapters.url_safety import (
    UnsafeTargetURLError,
    check_target_url,
)


MAX_TARGET_TIMEOUT_SECONDS = 300


def check_path(path: str) -> str:
    path = path.strip()

    if not path or any(not part for part in path.split(".")):
        raise ValueError(
            f"{path!r} is not a valid path: use dot-separated keys, "
            f"such as \"data.reply\"."
        )

    return path


class ResponseMapping(BaseModel):
    """
    Where to find each value in the endpoint's JSON response.
    Paths are dot-separated keys, with numbers for list items
    ("data.results.0.text").
    """

    model_config = ConfigDict(extra="forbid")

    answer_path: str = "answer"
    contexts_path: str = "contexts"

    # Keys within each context object.
    id_key: str = Field(default="id", min_length=1)
    text_key: str = Field(default="text", min_length=1)
    score_key: str = Field(default="score", min_length=1)

    # An object with optional input_tokens, output_tokens and cost.
    # None to ignore usage.
    usage_path: str | None = "usage"

    @field_validator("answer_path", "contexts_path", "usage_path")
    @classmethod
    def valid_path(cls, value: str | None) -> str | None:
        return None if value is None else check_path(value)


class HttpTarget(BaseModel):
    """
    An application endpoint to evaluate. For each example it is
    sent, as a POST with a JSON body:

        {"input": {...}, "parameters": {...}, "example_id": "..."}

    and must reply with JSON holding the retrieved contexts and,
    in "rag" mode, the answer.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal["http"] = "http"

    url: str = Field(min_length=1, max_length=2000)

    # rag: the endpoint retrieves and answers. retrieval: it only
    # retrieves, and only evaluators that do not need an answer
    # can be used.
    mode: Literal["rag", "retrieval"] = "rag"

    # Sent with every request, such as {"top_k": 5}. Experiments
    # that differ only in parameters compare retrieval settings.
    parameters: dict[str, Any] = Field(default_factory=dict)

    timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        le=MAX_TARGET_TIMEOUT_SECONDS,
    )

    response: ResponseMapping = Field(default_factory=ResponseMapping)

    @field_validator("url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        value = value.strip()

        try:
            check_target_url(value)

        except UnsafeTargetURLError as exc:
            raise ValueError(str(exc)) from exc

        return value
