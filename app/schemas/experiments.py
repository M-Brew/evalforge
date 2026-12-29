from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    computed_field,
    model_validator,
)

from app.adapters.target_config import HttpTarget


class EvaluatorConfig(BaseModel):
    name: str
    config: dict[str, Any] = Field(default_factory=dict)


class ExperimentCreate(BaseModel):
    project_id: UUID
    dataset_version_id: UUID

    name: str = Field(min_length=1, max_length=200)

    # A model experiment gives model_provider, model_name and
    # prompt_template. An endpoint experiment gives target
    # instead, and none of those.
    model_provider: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    model_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    model_parameters: dict[str, Any] = Field(
        default_factory=dict
    )

    prompt_template: str | None = Field(
        default=None,
        min_length=1,
        max_length=20_000,
    )

    target: HttpTarget | None = None

    evaluators: list[EvaluatorConfig] = Field(
        min_length=1,
    )

    @field_validator("name", "model_provider", "model_name")
    @classmethod
    def strip_required_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty.")

        return value

    @field_validator("evaluators")
    @classmethod
    def validate_unique_evaluators(
        cls,
        evaluators: list[EvaluatorConfig],
    ) -> list[EvaluatorConfig]:
        names = [item.name for item in evaluators]

        if len(names) != len(set(names)):
            raise ValueError(
                "An evaluator cannot be configured more than once."
            )

        return evaluators

    @model_validator(mode="after")
    def model_or_target(self) -> "ExperimentCreate":
        model_fields = {
            "model_provider": self.model_provider,
            "model_name": self.model_name,
            "prompt_template": self.prompt_template,
        }

        if self.target is None:
            missing = [
                name for name, value in model_fields.items()
                if value is None
            ]

            if missing:
                raise ValueError(
                    f"{', '.join(missing)} required: give "
                    f"model_provider, model_name and "
                    f"prompt_template for a model experiment, or a "
                    f"target to evaluate an endpoint."
                )

            return self

        given = [
            name for name, value in model_fields.items()
            if value is not None
        ]

        if self.model_parameters:
            given.append("model_parameters")

        if given:
            raise ValueError(
                f"{', '.join(given)} cannot be used with a target: "
                f"the endpoint does its own retrieval and "
                f"generation."
            )

        return self

    @property
    def target_type(self) -> str:
        return "model" if self.target is None else self.target.type


class ExperimentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    dataset_version_id: UUID
    name: str
    status: str
    target_type: str = "model"
    target_config: dict[str, Any] | None = None
    model_provider: str | None
    model_name: str | None
    model_parameters: dict[str, Any]
    prompt_template: str | None
    evaluator_config: dict[str, Any]
    started_at: datetime | None
    total_examples: int
    processed_examples: int
    successful_examples: int
    failed_examples: int
    celery_task_id: str | None = None
    completed_at: datetime | None
    created_at: datetime

    @field_validator("target_type", mode="before")
    @classmethod
    def default_target_type(cls, value: str | None) -> str:
        # Unsaved experiments have no server default yet.
        return value or "model"


class ExperimentResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    experiment_id: UUID
    dataset_example_id: UUID
    generated_output: str | None
    status: str
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost: float | None
    # Passages an endpoint target returned; null for model targets.
    retrieved_contexts: list[dict[str, Any]] | None = None
    error: str | None
    # "completed_with_errors" when an evaluator failed but the
    # model output is valid; null until evaluated.
    evaluation_status: str | None = None
    # More than one means a worker died while executing the
    # example and the model may have been called again.
    attempt_count: int = 0
    created_at: datetime

    @field_validator("attempt_count", mode="before")
    @classmethod
    def default_attempt_count(cls, value):
        # Unflushed rows have no server default yet.
        return 0 if value is None else value


class EvaluationResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    experiment_result_id: UUID
    evaluator_name: str
    score: float | None
    passed: bool | None
    explanation: str | None
    details: dict[str, Any] | None
    created_at: datetime


class ExperimentRunRead(BaseModel):
    experiment_id: UUID
    status: str
    total_examples: int
    completed_examples: int
    failed_examples: int


class ExperimentScheduleRead(BaseModel):
    experiment_id: UUID
    task_id: str
    status: str
    message: str


class ExperimentProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str

    total_examples: int
    processed_examples: int
    successful_examples: int
    failed_examples: int

    @computed_field
    @property
    def progress_percentage(self) -> float:
        if self.total_examples == 0:
            return 0.0

        return round(
            self.processed_examples
            / self.total_examples
            * 100,
            2,
        )

class ResultExampleRead(BaseModel):
    """The dataset example a result was generated for."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: str | None
    input: dict[str, Any]
    reference_answer: str | None
    reference_context: str | None
    reference_doc_ids: list[str] | dict[str, float] | None = None
    metadata: dict[str, Any] = Field(
        validation_alias="metadata_",
    )


class ExperimentResultDetailRead(ExperimentResultRead):
    """
    A result with its dataset example and evaluation results, so
    a client can show everything about an experiment's results
    without one request per result.
    """

    example: ResultExampleRead
    evaluations: list[EvaluationResultRead]
