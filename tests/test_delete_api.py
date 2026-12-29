"""
DELETE /datasets/{id} and /experiments/{id} with the services
mocked: routing, status codes and the error contract. Service
behaviour is tested against PostgreSQL in
tests/projects/test_deletion_db.py.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.db.session import get_db
from app.main import app
from app.services.authorization import (
    DatasetNotFoundError,
    DatasetVersionNotFoundError,
    ExperimentNotFoundError,
)
from app.services.dataset_service import DatasetInUseError
from app.services.experiment_service import (
    ExperimentActiveError,
    create_experiment,
)


@pytest.fixture
def client(authenticated):
    app.dependency_overrides[get_db] = lambda: MagicMock()
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_delete_dataset(client, current_user):
    dataset_id = uuid.uuid4()

    with patch("app.api.v1.datasets.delete_dataset") as delete:
        response = client.delete(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert delete.call_args.kwargs["dataset_id"] == dataset_id
    assert delete.call_args.kwargs["owner_id"] == current_user.id


def test_dataset_in_use_is_a_409_listing_the_experiments(client):
    experiments = [
        (uuid.uuid4(), f"run {i}", "completed") for i in range(7)
    ]
    error = DatasetInUseError(experiments)

    with patch("app.api.v1.datasets.delete_dataset", side_effect=error):
        response = client.delete(f"/api/v1/datasets/{uuid.uuid4()}")

    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "DATASET_IN_USE"
    assert body["details"]["experiment_count"] == 7
    assert len(body["details"]["experiments"]) == 5
    assert "'run 0'" in body["message"]
    assert "and 2 more" in body["message"]


def test_missing_dataset_is_a_404(client):
    with patch(
        "app.api.v1.datasets.delete_dataset",
        side_effect=DatasetNotFoundError("Dataset not found."),
    ):
        response = client.delete(f"/api/v1/datasets/{uuid.uuid4()}")

    assert response.status_code == 404


def test_delete_experiment(client, current_user):
    experiment_id = uuid.uuid4()

    with patch("app.api.v1.experiments.delete_experiment") as delete:
        response = client.delete(f"/api/v1/experiments/{experiment_id}")

    assert response.status_code == 204
    assert delete.call_args.args[1] == experiment_id
    assert delete.call_args.kwargs == {"owner_id": current_user.id}


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (
            ExperimentActiveError(
                "The experiment is running.",
                details={"status": "running"},
            ),
            409,
        ),
        (ExperimentNotFoundError("Experiment not found."), 404),
    ],
)
def test_experiment_delete_errors(client, error, status):
    with patch("app.api.v1.experiments.delete_experiment", side_effect=error):
        response = client.delete(f"/api/v1/experiments/{uuid.uuid4()}")

    assert response.status_code == status
    assert response.json()["error"]["code"] == error.code


def test_experiment_created_on_a_deleted_dataset_is_not_found():
    """
    The dataset was deleted between create_experiment's checks and
    its insert: the foreign key fails, reported as a missing
    version rather than a server error.
    """

    db = MagicMock()
    db.execute.return_value.all.return_value = []
    db.commit.side_effect = IntegrityError("insert", {}, Exception("fk"))

    with patch("app.services.experiment_service.get_owned_project"), patch(
        "app.services.experiment_service.get_owned_dataset_version"
    ):
        with pytest.raises(DatasetVersionNotFoundError):
            create_experiment(
                db,
                project_id=uuid.uuid4(),
                dataset_version_id=uuid.uuid4(),
                name="x",
                model_provider="openai",
                model_name="gpt-4o-mini",
                model_parameters={},
                prompt_template="{{ question }}",
                evaluator_config={"evaluators": [{"name": "exact_match"}]},
                owner_id=uuid.uuid4(),
            )

    db.rollback.assert_called()
