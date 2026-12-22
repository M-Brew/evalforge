"""
Integration tests against a real PostgreSQL database.

They run only when TEST_DATABASE_URL names a migrated database:

    docker run --rm -d --name evalforge-test-db \\
      -e POSTGRES_USER=evalforge -e POSTGRES_PASSWORD=test-password \\
      -e POSTGRES_DB=evalforge_test -p 5433:5432 postgres:17-alpine
    DATABASE_URL=postgresql+psycopg://evalforge:test-password@localhost:5433/evalforge_test \\
      alembic upgrade head
    TEST_DATABASE_URL=postgresql+psycopg://evalforge:test-password@localhost:5433/evalforge_test \\
      pytest tests/integration

Unlike the rolled-back transactions of the service tests, these
tests commit, because they exercise behaviour between separate
connections (row locks, SKIP LOCKED, leases). Each test removes
only the rows it created; nothing is truncated, but use a
dedicated database anyway.
"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    Experiment,
    OutboxEvent,
    Project,
    User,
)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def pytest_collection_modifyitems(config, items):
    if TEST_DATABASE_URL:
        return

    skip = pytest.mark.skip(reason="Set TEST_DATABASE_URL to run integration tests.")

    for item in items:
        if "tests/integration" in str(item.fspath):
            item.add_marker(skip)


PASSWORD = "correct horse battery staple"

# Hashing is deliberately slow; one hash serves every fixture user.
_PASSWORD_HASH = None


def password_hash() -> str:
    global _PASSWORD_HASH

    if _PASSWORD_HASH is None:
        _PASSWORD_HASH = hash_password(PASSWORD)

    return _PASSWORD_HASH


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(TEST_DATABASE_URL, pool_size=10)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False)


class Created:
    """Records users created by a test, to delete their data afterwards."""

    def __init__(self):
        self.user_ids: list[uuid.UUID] = []
        self.experiment_ids: list[str] = []

    def cleanup(self, db: Session) -> None:
        experiment_ids = [
            str(experiment_id)
            for experiment_id in db.scalars(
                select(Experiment.id)
                .join(Project, Experiment.project_id == Project.id)
                .where(Project.owner_id.in_(self.user_ids))
            )
        ] + self.experiment_ids

        if experiment_ids:
            db.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.payload["experiment_id"].astext.in_(
                        experiment_ids
                    )
                )
            )

        # Experiments first: their results reference examples
        # with ON DELETE RESTRICT.
        project_ids = select(Project.id).where(
            Project.owner_id.in_(self.user_ids)
        )
        db.execute(delete(Experiment).where(Experiment.project_id.in_(project_ids)))
        db.execute(delete(Project).where(Project.owner_id.in_(self.user_ids)))
        db.execute(delete(User).where(User.id.in_(self.user_ids)))
        db.commit()


@pytest.fixture
def created(session_factory):
    tracker = Created()

    yield tracker

    with session_factory() as db:
        tracker.cleanup(db)


@pytest.fixture
def db(session_factory):
    with session_factory() as session:
        yield session


# --- Builders --------------------------------------------------------


@pytest.fixture
def make_user(db, created):
    def build(*, active: bool = True, email: str | None = None) -> User:
        user = User(
            email=email or f"user-{uuid.uuid4().hex[:12]}@example.com",
            password_hash=password_hash(),
            is_active=active,
        )
        db.add(user)
        db.commit()
        created.user_ids.append(user.id)
        return user

    return build


@pytest.fixture
def make_project(db):
    def build(owner: User) -> Project:
        tag = uuid.uuid4().hex[:10]
        project = Project(owner_id=owner.id, name=f"P {tag}", slug=f"p-{tag}")
        db.add(project)
        db.commit()
        return project

    return build


@pytest.fixture
def make_version(db):
    def build(project: Project, questions=("q1", "q2")) -> DatasetVersion:
        dataset = Dataset(project_id=project.id, name="QA")
        db.add(dataset)
        db.flush()

        version = DatasetVersion(dataset_id=dataset.id, version=1)
        db.add(version)
        db.flush()

        db.add_all(
            DatasetExample(
                dataset_version_id=version.id,
                external_id=question,
                input={"question": question},
                reference_answer=f"answer {question}",
                metadata_={},
            )
            for question in questions
        )
        db.commit()
        return version

    return build


@pytest.fixture
def make_experiment(db):
    def build(
        project: Project,
        version: DatasetVersion,
        *,
        status: str = "pending",
        task_id: str | None = None,
    ) -> Experiment:
        experiment = Experiment(
            project_id=project.id,
            dataset_version_id=version.id,
            name=f"exp-{uuid.uuid4().hex[:6]}",
            status=status,
            celery_task_id=task_id,
            model_provider="test",
            model_name="model",
            model_parameters={},
            prompt_template="{{ question }}",
            evaluator_config={"evaluators": [{"name": "exact_match"}]},
        )
        db.add(experiment)
        db.commit()
        return experiment

    return build


# --- API -------------------------------------------------------------


@pytest.fixture
def api(session_factory):
    """A TestClient whose requests use the test database."""

    def get_test_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db

    yield TestClient(app)

    app.dependency_overrides.clear()


def login(api: TestClient, user: User) -> dict[str, str]:
    """Bearer headers for ``user``."""

    response = api.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text

    return {"Authorization": f"Bearer {response.json()['access_token']}"}
