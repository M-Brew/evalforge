"""
project_service against a real PostgreSQL database.

These tests check what mocks cannot: slug uniqueness, row counts,
and that deleting a project with experiments works despite the
ON DELETE RESTRICT foreign keys from experiments to dataset
versions and from results to dataset examples.

They run only when TEST_DATABASE_URL is set, e.g.

    TEST_DATABASE_URL=postgresql+psycopg://evalforge:evalforge_dev@localhost:5432/evalforge \\
        pytest tests/projects -v

The database must be migrated to head. Each test runs inside a
transaction that is rolled back afterwards (the service's
commits become savepoints), so no data is left behind, even in
a development database.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
    Project,
)
from app.schemas.projects import ProjectCreate, ProjectUpdate
from app.services.project_service import (
    ProjectHasActiveExperimentsError,
    ProjectNotEmptyError,
    ProjectNotFoundError,
    ProjectSlugConflictError,
    create_project,
    delete_project,
    get_project,
    get_project_by_slug,
    get_project_summary,
    list_projects,
    update_project,
)


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL tests.",
)


@pytest.fixture
def db():
    engine = create_engine(TEST_DATABASE_URL)
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture
def tag():
    """Unique text, so tests ignore projects already in the DB."""

    return uuid.uuid4().hex[:10]


def new_project(db, name, **kwargs) -> Project:
    return create_project(db, ProjectCreate(name=name, **kwargs))


def populate(db, project, *, experiment_statuses=("completed",)):
    """A dataset, version and two examples, plus experiments
    with results and evaluation results for each example."""

    dataset = Dataset(project_id=project.id, name="Support")
    db.add(dataset)
    db.flush()

    version = DatasetVersion(dataset_id=dataset.id, version=1)
    db.add(version)
    db.flush()

    examples = [
        DatasetExample(
            dataset_version_id=version.id,
            input={"question": f"q{i}"},
            metadata_={},
        )
        for i in range(2)
    ]
    db.add_all(examples)
    db.flush()

    for status in experiment_statuses:
        experiment = Experiment(
            project_id=project.id,
            dataset_version_id=version.id,
            name=f"exp-{status}",
            status=status,
            model_provider="anthropic",
            model_name="claude-opus-5-5",
            model_parameters={},
            prompt_template="{{ question }}",
            evaluator_config={"evaluators": []},
        )
        db.add(experiment)
        db.flush()

        for example in examples:
            result = ExperimentResult(
                experiment_id=experiment.id,
                dataset_example_id=example.id,
                status="completed",
                generated_output="answer",
            )
            db.add(result)
            db.flush()

            db.add(
                EvaluationResult(
                    experiment_result_id=result.id,
                    evaluator_name="exact_match",
                    details={},
                )
            )

    db.commit()

    return dataset


def count(db, model, *conditions) -> int:
    return db.scalar(
        select(func.count()).select_from(model).where(*conditions)
    )


def rows_for(db, project_id) -> dict[str, int]:
    """Every row belonging to the project, by table."""

    experiment_ids = select(Experiment.id).where(
        Experiment.project_id == project_id
    )
    dataset_ids = select(Dataset.id).where(
        Dataset.project_id == project_id
    )
    version_ids = select(DatasetVersion.id).where(
        DatasetVersion.dataset_id.in_(dataset_ids)
    )
    result_ids = select(ExperimentResult.id).where(
        ExperimentResult.experiment_id.in_(experiment_ids)
    )

    return {
        "projects": count(db, Project, Project.id == project_id),
        "datasets": count(db, Dataset, Dataset.id.in_(dataset_ids)),
        "versions": count(
            db, DatasetVersion, DatasetVersion.id.in_(version_ids)
        ),
        "examples": count(
            db,
            DatasetExample,
            DatasetExample.dataset_version_id.in_(version_ids),
        ),
        "experiments": count(
            db, Experiment, Experiment.id.in_(experiment_ids)
        ),
        "results": count(
            db, ExperimentResult, ExperimentResult.id.in_(result_ids)
        ),
        "evaluations": count(
            db,
            EvaluationResult,
            EvaluationResult.experiment_result_id.in_(result_ids),
        ),
    }


# --- Create and slugs ------------------------------------------------


def test_create_generates_slug_from_name(db, tag):
    project = new_project(db, f"Telecom Support {tag}")

    assert project.slug == f"telecom-support-{tag}"
    assert project.created_at is not None
    assert project.updated_at is not None


def test_generated_slug_gets_a_suffix_when_taken(db, tag):
    first = new_project(db, f"Support {tag}")
    second = new_project(db, f"Support {tag}")
    third = new_project(db, f"support  {tag}!")

    assert [first.slug, second.slug, third.slug] == [
        f"support-{tag}",
        f"support-{tag}-2",
        f"support-{tag}-3",
    ]


def test_explicit_slug_that_is_taken_is_rejected(db, tag):
    new_project(db, "One", slug=f"slug-{tag}")

    with pytest.raises(ProjectSlugConflictError):
        new_project(db, "Two", slug=f"slug-{tag}")


def test_name_without_ascii_characters_gets_default_slug(db):
    project = new_project(db, "日本語")

    assert project.slug.startswith("project")


# --- Read ------------------------------------------------------------


def test_get_by_id_and_slug(db, tag):
    project = new_project(db, f"Lookup {tag}")

    assert get_project(db, project.id).id == project.id
    assert get_project_by_slug(db, project.slug).id == project.id

    with pytest.raises(ProjectNotFoundError):
        get_project(db, uuid.uuid4())

    with pytest.raises(ProjectNotFoundError):
        get_project_by_slug(db, f"missing-{tag}")


def test_list_searches_and_pages(db, tag):
    for i in range(5):
        new_project(db, f"Search {tag} {i}")

    new_project(db, f"Other {uuid.uuid4().hex}")

    projects, total = list_projects(
        db,
        search=tag.upper(),
        limit=2,
        offset=0,
    )
    rest, _ = list_projects(db, search=tag, limit=10, offset=2)

    assert total == 5
    assert len(projects) == 2
    assert len(rest) == 3
    assert {p.id for p in projects}.isdisjoint({p.id for p in rest})


def test_search_wildcards_match_literally(db, tag):
    new_project(db, f"100% {tag}")
    new_project(db, f"100 {tag}")

    projects, total = list_projects(db, search=f"100% {tag}")

    assert total == 1
    assert projects[0].name == f"100% {tag}"


# --- Update ----------------------------------------------------------


def test_rename_keeps_slug(db, tag):
    project = new_project(db, f"Before {tag}")
    slug = project.slug

    updated = update_project(
        db,
        project.id,
        ProjectUpdate(name=f"After {tag}"),
    )

    assert updated.name == f"After {tag}"
    assert updated.slug == slug


def test_update_slug_and_clear_description(db, tag):
    project = new_project(db, f"P {tag}", description="text")

    updated = update_project(
        db,
        project.id,
        ProjectUpdate(slug=f"new-{tag}", description=None),
    )

    assert updated.slug == f"new-{tag}"
    assert updated.description is None


def test_update_to_taken_slug_is_rejected(db, tag):
    new_project(db, "One", slug=f"one-{tag}")
    two = new_project(db, "Two", slug=f"two-{tag}")

    with pytest.raises(ProjectSlugConflictError, match=f"one-{tag}"):
        update_project(db, two.id, ProjectUpdate(slug=f"one-{tag}"))

    assert get_project(db, two.id).slug == f"two-{tag}"


def test_update_to_own_slug_is_allowed(db, tag):
    project = new_project(db, "Same", slug=f"same-{tag}")

    updated = update_project(
        db,
        project.id,
        ProjectUpdate(slug=f"same-{tag}"),
    )

    assert updated.slug == f"same-{tag}"


# --- Summary ---------------------------------------------------------


def test_summary_counts_everything_in_the_project(db, tag):
    project = new_project(db, f"Summary {tag}")
    populate(db, project, experiment_statuses=("completed", "pending"))

    summary = get_project_summary(db, project.id)

    assert summary["dataset_count"] == 1
    assert summary["dataset_version_count"] == 1
    assert summary["example_count"] == 2
    assert summary["experiment_count"] == 2
    assert summary["experiments_by_status"] == {
        "completed": 1,
        "pending": 1,
    }
    assert summary["active_experiment_count"] == 0


# --- Delete ----------------------------------------------------------


def test_delete_empty_project(db, tag):
    project = new_project(db, f"Empty {tag}")

    delete_project(db, project.id)

    with pytest.raises(ProjectNotFoundError):
        get_project(db, project.id)


def test_delete_missing_project(db):
    with pytest.raises(ProjectNotFoundError):
        delete_project(db, uuid.uuid4())


def test_project_with_data_is_kept_without_force(db, tag):
    project = new_project(db, f"Full {tag}")
    populate(db, project)
    before = rows_for(db, project.id)

    with pytest.raises(ProjectNotEmptyError) as error:
        delete_project(db, project.id)

    assert error.value.dataset_count == 1
    assert error.value.experiment_count == 1
    assert rows_for(db, project.id) == before


def test_project_with_only_datasets_is_kept_without_force(db, tag):
    project = new_project(db, f"Datasets {tag}")
    populate(db, project, experiment_statuses=())

    with pytest.raises(ProjectNotEmptyError):
        delete_project(db, project.id)


def test_force_deletes_project_and_all_its_data(db, tag):
    project = new_project(db, f"Full {tag}")
    populate(
        db,
        project,
        experiment_statuses=(
            "completed",
            "failed",
            "completed_with_errors",
            "pending",
        ),
    )
    assert rows_for(db, project.id) == {
        "projects": 1,
        "datasets": 1,
        "versions": 1,
        "examples": 2,
        "experiments": 4,
        "results": 8,
        "evaluations": 8,
    }

    delete_project(db, project.id, force=True)

    assert set(rows_for(db, project.id).values()) == {0}


def test_force_delete_leaves_other_projects_alone(db, tag):
    doomed = new_project(db, f"Doomed {tag}")
    kept = new_project(db, f"Kept {tag}")
    populate(db, doomed)
    populate(db, kept)
    kept_rows = rows_for(db, kept.id)

    delete_project(db, doomed.id, force=True)

    assert rows_for(db, kept.id) == kept_rows


@pytest.mark.parametrize("status", ["queued", "running"])
@pytest.mark.parametrize("force", [False, True])
def test_project_with_active_experiment_is_never_deleted(
    db, tag, status, force
):
    project = new_project(db, f"Active {tag}")
    populate(db, project, experiment_statuses=("completed", status))
    before = rows_for(db, project.id)

    with pytest.raises(ProjectHasActiveExperimentsError) as error:
        delete_project(db, project.id, force=force)

    assert error.value.active_experiment_count == 1
    assert rows_for(db, project.id) == before
