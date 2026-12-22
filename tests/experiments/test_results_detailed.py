"""
GET /api/v1/experiments/{id}/results/detailed.

The API tests mock the service. The service tests run against
PostgreSQL only when TEST_DATABASE_URL is set (see
tests/projects/test_project_service_db.py), inside a transaction
that is rolled back afterwards.
"""

import os
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import app
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
    Project,
    User,
)
from app.services.experiment_service import (
    ExperimentNotFoundError,
    list_experiment_results_detailed,
)


ROUTER = "app.api.v1.experiments"
NOW = datetime.now(timezone.utc)


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()

    yield TestClient(app)

    app.dependency_overrides.clear()


def make_row():
    example = DatasetExample(
        id=uuid.uuid4(),
        external_id="geo-001",
        input={"question": "What is the capital of Ghana?"},
        reference_answer="Accra",
        reference_context=None,
        metadata_={"category": "geography"},
    )
    result = ExperimentResult(
        id=uuid.uuid4(),
        experiment_id=uuid.uuid4(),
        dataset_example_id=example.id,
        generated_output="Accra",
        status="completed",
        latency_ms=900,
        input_tokens=60,
        output_tokens=3,
        estimated_cost=0.0003,
        error=None,
        created_at=NOW,
    )
    evaluation = EvaluationResult(
        id=uuid.uuid4(),
        experiment_result_id=result.id,
        evaluator_name="exact_match",
        score=1.0,
        passed=True,
        explanation="Matched.",
        details={"expected": "Accra"},
        created_at=NOW,
    )

    return result, example, [evaluation]


def test_returns_results_with_example_and_evaluations(client):
    row = make_row()

    with patch(
        f"{ROUTER}.list_experiment_results_detailed",
        return_value=[row],
    ):
        response = client.get(
            f"/api/v1/experiments/{uuid.uuid4()}/results/detailed"
        )

    assert response.status_code == 200
    [body] = response.json()
    assert body["generated_output"] == "Accra"
    assert body["example"]["external_id"] == "geo-001"
    assert body["example"]["reference_answer"] == "Accra"
    assert body["example"]["metadata"] == {"category": "geography"}
    assert [e["evaluator_name"] for e in body["evaluations"]] == [
        "exact_match"
    ]


def test_unknown_experiment_returns_404(client):
    with patch(
        f"{ROUTER}.list_experiment_results_detailed",
        side_effect=ExperimentNotFoundError("Experiment not found."),
    ):
        response = client.get(
            f"/api/v1/experiments/{uuid.uuid4()}/results/detailed"
        )

    assert response.status_code == 404


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

requires_db = pytest.mark.skipif(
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
def owner(db) -> User:
    user = User(
        email=f"detail-{uuid.uuid4().hex[:10]}@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    return user


def make_experiment(db, owner):
    """Three examples inserted in one transaction, results written
    in a different order, evaluations stored out of config order."""

    tag = uuid.uuid4().hex[:10]
    project = Project(
        owner_id=owner.id,
        name=f"Detail {tag}",
        slug=f"detail-{tag}",
    )
    db.add(project)
    db.flush()

    dataset = Dataset(project_id=project.id, name="QA")
    db.add(dataset)
    db.flush()

    version = DatasetVersion(dataset_id=dataset.id, version=1)
    db.add(version)
    db.flush()

    examples = {
        external_id: DatasetExample(
            dataset_version_id=version.id,
            external_id=external_id,
            input={"question": external_id},
            reference_answer="answer",
            metadata_={},
        )
        for external_id in ("q-003", "q-001", "q-002")
    }
    db.add_all(examples.values())
    db.flush()

    experiment = Experiment(
        project_id=project.id,
        dataset_version_id=version.id,
        name="detail",
        status="completed",
        model_provider="anthropic",
        model_name="claude-opus-5-5",
        model_parameters={},
        prompt_template="{{ question }}",
        evaluator_config={
            "evaluators": [
                {"name": "semantic_similarity", "config": {}},
                {"name": "exact_match", "config": {}},
            ]
        },
    )
    db.add(experiment)
    db.flush()

    for external_id in ("q-002", "q-003", "q-001"):
        result = ExperimentResult(
            experiment_id=experiment.id,
            dataset_example_id=examples[external_id].id,
            status="completed",
            generated_output=f"out {external_id}",
        )
        db.add(result)
        db.flush()

        for name in ("exact_match", "semantic_similarity"):
            db.add(
                EvaluationResult(
                    experiment_result_id=result.id,
                    evaluator_name=name,
                    score=1.0,
                    passed=True,
                )
            )

    db.flush()
    db.expire_all()

    return experiment


@requires_db
def test_results_follow_example_order_not_completion_order(db, owner):
    experiment = make_experiment(db, owner)

    rows = list_experiment_results_detailed(
        db, experiment.id, owner_id=owner.id
    )

    assert [example.external_id for _, example, _ in rows] == [
        "q-001",
        "q-002",
        "q-003",
    ]
    for result, example, _ in rows:
        assert result.generated_output == f"out {example.external_id}"


@requires_db
def test_evaluations_follow_evaluator_config_order(db, owner):
    experiment = make_experiment(db, owner)

    rows = list_experiment_results_detailed(
        db, experiment.id, owner_id=owner.id
    )

    for _, _, evaluations in rows:
        assert [e.evaluator_name for e in evaluations] == [
            "semantic_similarity",
            "exact_match",
        ]


@requires_db
def test_query_count_does_not_grow_with_results(db, owner):
    # Read the ID first: make_experiment expires the instance, so
    # touching it would issue a reload that this test would count.
    experiment_id = make_experiment(db, owner).id
    owner_id = owner.id
    statements = []

    def count(_conn, _cursor, statement, *_args):
        statements.append(statement)

    event.listen(db.bind, "before_cursor_execute", count)
    try:
        list_experiment_results_detailed(
            db, experiment_id, owner_id=owner_id
        )
    finally:
        event.remove(db.bind, "before_cursor_execute", count)

    # Experiment, results joined with examples, evaluations.
    assert len(statements) == 3, statements


@requires_db
def test_unknown_experiment_raises(db, owner):
    with pytest.raises(ExperimentNotFoundError):
        list_experiment_results_detailed(
            db, uuid.uuid4(), owner_id=owner.id
        )


@requires_db
def test_another_users_experiment_is_not_found(db, owner):
    experiment = make_experiment(db, owner)
    stranger = User(email=f"s-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    db.add(stranger)
    db.flush()

    with pytest.raises(ExperimentNotFoundError):
        list_experiment_results_detailed(
            db, experiment.id, owner_id=stranger.id
        )
