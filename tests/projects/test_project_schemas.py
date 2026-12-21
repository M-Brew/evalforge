import pytest
from pydantic import ValidationError

from app.schemas.projects import ProjectCreate, ProjectUpdate
from app.services.project_service import slugify


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Telecom Support", "telecom-support"),
        ("  Telecom   Support (RAG) v2 ", "telecom-support-rag-v2"),
        ("Café Évaluation", "cafe-evaluation"),
        ("already-a-slug", "already-a-slug"),
        ("___", ""),
        ("日本語", ""),
    ],
)
def test_slugify(name, slug):
    assert slugify(name) == slug


def test_slugify_truncates_without_a_trailing_hyphen():
    assert slugify("abcd efgh", max_length=5) == "abcd"


def test_create_trims_name_and_blank_description():
    data = ProjectCreate(name="  Telecom  ", description="   ")

    assert data.name == "Telecom"
    assert data.description is None
    assert data.slug is None


@pytest.mark.parametrize("name", ["", "   "])
def test_create_rejects_empty_name(name):
    with pytest.raises(ValidationError):
        ProjectCreate(name=name)


def test_create_rejects_overlong_name():
    with pytest.raises(ValidationError):
        ProjectCreate(name="x" * 151)


@pytest.mark.parametrize(
    "slug",
    ["Telecom", "telecom support", "-telecom", "telecom-", "a--b", "a_b"],
)
def test_create_rejects_invalid_slug(slug):
    with pytest.raises(ValidationError, match="lowercase"):
        ProjectCreate(name="Telecom", slug=slug)


def test_create_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        ProjectCreate(name="Telecom", titel="typo")


def test_update_tracks_only_sent_fields():
    data = ProjectUpdate(name="Renamed")

    assert data.model_dump(exclude_unset=True) == {"name": "Renamed"}


def test_update_can_clear_description():
    data = ProjectUpdate(description=None)

    assert data.model_dump(exclude_unset=True) == {"description": None}


@pytest.mark.parametrize("field", ["name", "slug"])
def test_update_rejects_null_name_or_slug(field):
    with pytest.raises(ValidationError, match="cannot be null"):
        ProjectUpdate(**{field: None})
