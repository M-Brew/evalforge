import re
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


# Lengths match the projects table.
NAME_MAX_LENGTH = 150
SLUG_MAX_LENGTH = 180

# Lowercase letters and digits in hyphen-separated groups:
# "telecom-support", "rag-eval-2".
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _clean_name(value: str) -> str:
    value = value.strip()

    if not value:
        raise ValueError("Project name cannot be empty.")

    return value


def _clean_slug(value: str) -> str:
    if not SLUG_PATTERN.fullmatch(value):
        raise ValueError(
            "Slug must contain only lowercase letters, digits "
            "and single hyphens between them, e.g. "
            "'telecom-support'."
        )

    return value


def _clean_description(value: str | None) -> str | None:
    if value is None:
        return None

    value = value.strip()

    # A blank description is stored as no description.
    return value or None


ProjectName = Annotated[
    str,
    Field(min_length=1, max_length=NAME_MAX_LENGTH),
    AfterValidator(_clean_name),
]

ProjectSlug = Annotated[
    str,
    Field(min_length=1, max_length=SLUG_MAX_LENGTH),
    AfterValidator(_clean_slug),
]

ProjectDescription = Annotated[
    str | None,
    AfterValidator(_clean_description),
]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProjectName

    # Generated from the name when omitted.
    slug: ProjectSlug | None = None

    description: ProjectDescription = None


class ProjectUpdate(BaseModel):
    """
    Partial update: only the fields sent are changed.

    Renaming a project does not change its slug, so existing
    links keep working; send ``slug`` to change it explicitly.
    Send ``"description": null`` to clear the description.
    Unknown fields are rejected so that a misspelt field is an
    error rather than a silent no-op.
    """

    model_config = ConfigDict(extra="forbid")

    name: ProjectName | None = None
    slug: ProjectSlug | None = None
    description: ProjectDescription = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "ProjectUpdate":
        for field in ("name", "slug"):
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(
                    f"Project {field} cannot be null."
                )

        return self


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class ProjectSummary(BaseModel):
    """What a project contains; also what a delete would remove."""

    project: ProjectRead

    dataset_count: int
    dataset_version_count: int
    example_count: int

    experiment_count: int
    experiments_by_status: dict[str, int]

    # Queued or running experiments: a project with any of these
    # cannot be deleted.
    active_experiment_count: int
