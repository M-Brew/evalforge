"""
Scheduling through the transactional outbox, and the dispatcher.
"""

import threading
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.entities import Experiment, OutboxEvent
from app.outbox.dispatcher import (
    EXECUTE_EXPERIMENT_EVENT,
    DEFAULT_DEAD_LETTER_HANDLERS,
    dispatch_pending_events,
)
from app.services.experiment_service import (
    ActiveExperimentLimitError,
    ExperimentNotFoundError,
    ExperimentNotPendingError,
    schedule_experiment,
)


def events_for(db, experiment) -> list[OutboxEvent]:
    return list(
        db.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.payload["experiment_id"].astext
                == str(experiment.id)
            )
            .order_by(OutboxEvent.created_at)
        )
    )


@pytest.fixture
def setup(make_user, make_project, make_version, make_experiment):
    owner = make_user()
    project = make_project(owner)
    version = make_version(project)
    experiment = make_experiment(project, version)

    return owner, project, version, experiment


class Recorder:
    """A publisher that records payloads, or fails on demand."""

    def __init__(self, fail_with: Exception | None = None):
        self.fail_with = fail_with
        self.payloads: list[dict] = []

    def __call__(self, payload):
        if self.fail_with is not None:
            raise self.fail_with

        self.payloads.append(payload)


def dispatch(db, publisher, **kwargs):
    return dispatch_pending_events(
        db,
        publishers={EXECUTE_EXPERIMENT_EVENT: publisher},
        **kwargs,
    )


def only_ours(experiment):
    """Filter a recorder's payloads to this test's experiment."""

    return lambda payload: payload["experiment_id"] == str(experiment.id)


# --- Scheduling ------------------------------------------------------


def test_scheduling_commits_the_status_and_the_event_together(db, setup):
    owner, _, _, experiment = setup

    scheduled = schedule_experiment(db, experiment.id, owner_id=owner.id)

    db.expire_all()
    assert experiment.status == "queued"
    assert experiment.celery_task_id == scheduled.task_id

    [event] = events_for(db, experiment)
    assert event.status == "pending"
    assert event.event_type == EXECUTE_EXPERIMENT_EVENT
    assert event.payload["task_id"] == scheduled.task_id
    assert "traceparent" in event.payload["trace_context"] or (
        event.payload["trace_context"] == {}
    )


def test_scheduling_twice_is_rejected_and_writes_one_event(db, setup):
    owner, _, _, experiment = setup

    schedule_experiment(db, experiment.id, owner_id=owner.id)

    with pytest.raises(ExperimentNotPendingError):
        schedule_experiment(db, experiment.id, owner_id=owner.id)

    assert len(events_for(db, experiment)) == 1


def test_failed_transaction_writes_neither(db, setup, monkeypatch):
    owner, _, _, experiment = setup

    monkeypatch.setattr(settings, "max_active_experiments_per_project", 0)

    with pytest.raises(ActiveExperimentLimitError):
        schedule_experiment(db, experiment.id, owner_id=owner.id)

    db.expire_all()
    assert experiment.status == "pending"
    assert experiment.celery_task_id is None
    assert events_for(db, experiment) == []


def test_active_experiment_limit(db, setup, make_experiment, monkeypatch):
    owner, project, version, first = setup
    second = make_experiment(project, version)

    monkeypatch.setattr(settings, "max_active_experiments_per_project", 1)

    schedule_experiment(db, first.id, owner_id=owner.id)

    with pytest.raises(ActiveExperimentLimitError) as exc_info:
        schedule_experiment(db, second.id, owner_id=owner.id)

    assert exc_info.value.status_code == 429


def test_concurrent_schedules_cannot_both_pass_the_limit(
    session_factory,
    setup,
    make_experiment,
    monkeypatch,
):
    owner, project, version, first = setup
    second = make_experiment(project, version)
    monkeypatch.setattr(settings, "max_active_experiments_per_project", 1)

    outcomes = []
    barrier = threading.Barrier(2)

    def schedule(experiment_id):
        with session_factory() as db:
            barrier.wait()
            try:
                schedule_experiment(db, experiment_id, owner_id=owner.id)
                outcomes.append("scheduled")
            except ActiveExperimentLimitError:
                outcomes.append("limited")

    threads = [
        threading.Thread(target=schedule, args=(experiment.id,))
        for experiment in (first, second)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == ["limited", "scheduled"]


def test_another_users_experiment_cannot_be_scheduled(db, setup, make_user):
    _, _, _, experiment = setup

    with pytest.raises(ExperimentNotFoundError):
        schedule_experiment(db, experiment.id, owner_id=make_user().id)


# --- Dispatching -----------------------------------------------------


def test_pending_event_is_published_once(db, setup):
    owner, _, _, experiment = setup
    scheduled = schedule_experiment(db, experiment.id, owner_id=owner.id)
    publisher = Recorder()

    dispatch(db, publisher)
    dispatch(db, publisher)

    ours = list(filter(only_ours(experiment), publisher.payloads))
    assert [p["task_id"] for p in ours] == [scheduled.task_id]

    [event] = events_for(db, experiment)
    assert event.status == "published"
    assert event.published_at is not None


def test_broker_failure_leaves_the_event_pending(db, setup):
    owner, _, _, experiment = setup
    schedule_experiment(db, experiment.id, owner_id=owner.id)

    summary = dispatch(db, Recorder(fail_with=ConnectionError("Redis down")))

    assert summary.retried >= 1

    [event] = events_for(db, experiment)
    db.refresh(event)
    assert event.status == "pending"
    assert event.attempts == 1
    assert "Redis down" in event.last_error
    # Not retried before its backoff has passed.
    assert event.available_at > datetime.now(timezone.utc)

    db.refresh(experiment)
    assert experiment.status == "queued"


def test_event_is_published_after_the_broker_recovers(db, setup):
    owner, _, _, experiment = setup
    schedule_experiment(db, experiment.id, owner_id=owner.id)
    dispatch(db, Recorder(fail_with=ConnectionError("Redis down")))

    [event] = events_for(db, experiment)
    event.available_at = datetime.now(timezone.utc)
    db.commit()

    publisher = Recorder()
    dispatch(db, publisher)

    db.refresh(event)
    assert event.status == "published"
    assert any(map(only_ours(experiment), publisher.payloads))


def test_event_is_dead_lettered_after_max_attempts(db, setup):
    owner, _, _, experiment = setup
    schedule_experiment(db, experiment.id, owner_id=owner.id)

    [event] = events_for(db, experiment)
    event.attempts = 2
    db.commit()

    dispatch_pending_events(
        db,
        publishers={EXECUTE_EXPERIMENT_EVENT: Recorder(ConnectionError("down"))},
        dead_letter_handlers=DEFAULT_DEAD_LETTER_HANDLERS,
        max_attempts=3,
    )

    db.refresh(event)
    db.refresh(experiment)
    assert event.status == "failed"
    assert event.attempts == 3
    # The experiment can be scheduled again.
    assert experiment.status == "pending"
    assert experiment.celery_task_id is None


def test_concurrent_dispatchers_never_claim_the_same_event(
    session_factory,
    setup,
):
    owner, _, _, experiment = setup

    with session_factory() as db:
        schedule_experiment(db, experiment.id, owner_id=owner.id)

    published = []
    in_publish = threading.Event()
    release = threading.Event()

    def slow_publisher(payload):
        published.append(payload["task_id"])
        in_publish.set()
        release.wait(timeout=5)

    def fast_publisher(payload):
        published.append(payload["task_id"])

    def run(publisher):
        with session_factory() as db:
            dispatch(db, publisher)

    first = threading.Thread(target=run, args=(slow_publisher,))
    first.start()
    in_publish.wait(timeout=5)

    # While the first dispatcher holds its events, a second one
    # skips them instead of waiting or publishing them too.
    run(fast_publisher)

    release.set()
    first.join()

    with session_factory() as db:
        [event] = events_for(db, experiment)
        assert event.status == "published"

    assert published.count(event.payload["task_id"]) == 1
