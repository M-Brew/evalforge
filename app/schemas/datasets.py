import math
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class DatasetCreate(BaseModel):

    project_id: UUID

    name: str = Field(
        min_length=1,
        max_length=200,
    )

    description: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError(
                "Dataset name cannot be empty."
            )

        return value


class DatasetRead(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    project_id: UUID
    name: str
    description: str | None
    created_at: datetime


class DatasetExampleCreate(BaseModel):

    external_id: str | None = None

    input: dict[str, Any]

    reference_answer: str | None = None

    reference_context: str | None = None

    # The passages that are relevant to the question, by id: a
    # list, or an object of {id: grade} for graded relevance (a
    # grade of 0 means not relevant). An empty list says no
    # passage is relevant, such as for an unanswerable question.
    reference_doc_ids: list[str] | dict[str, float] | None = None

    metadata: dict[str, Any] = Field(
        default_factory=dict,
    )

    @field_validator("reference_doc_ids")
    @classmethod
    def validate_reference_doc_ids(
        cls,
        value: list[str] | dict[str, float] | None,
    ) -> list[str] | dict[str, float] | None:

        if value is None:
            return None

        ids = list(value)

        if any(not doc_id.strip() for doc_id in ids):
            raise ValueError(
                "reference_doc_ids cannot contain a blank id."
            )

        if isinstance(value, dict):
            for doc_id, grade in value.items():
                if not math.isfinite(grade) or grade < 0:
                    raise ValueError(
                        f"The grade for {doc_id!r} in "
                        "reference_doc_ids must be a number of "
                        "0 or more."
                    )

            return value

        if len(ids) != len(set(ids)):
            raise ValueError(
                "reference_doc_ids contains a duplicate id."
            )

        return value

    @field_validator("input")
    @classmethod
    def validate_input(
        cls,
        value: dict[str, Any],
    ) -> dict[str, Any]:

        if not value:
            raise ValueError(
                "Input cannot be an empty object."
            )

        return value


class DatasetExampleRead(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    external_id: str | None

    input: dict[str, Any]

    reference_answer: str | None

    reference_context: str | None

    reference_doc_ids: list[str] | dict[str, float] | None = None

    metadata: dict[str, Any] = Field(
        validation_alias="metadata_",
    )

    created_at: datetime


class DatasetVersionRead(BaseModel):

    id: UUID
    dataset_id: UUID
    version: int
    example_count: int
    created_at: datetime