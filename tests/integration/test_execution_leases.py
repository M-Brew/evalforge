"""
Per-example leases and duplicate task delivery, against
PostgreSQL. These are the guarantees the in-memory store in
tests/fakes.py only imitates.
"""

import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.adapters.base import ModelAdapter, ModelRequest, ModelResponse
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.exact_match import ExactMatchEvaluator
from app.evaluation.registry import EvaluatorRegistry
from app.experiments.evaluation_bridge import ExperimentEvaluationBridge
from app.experiments.execution_store import (
    LeaseLostError,
    PostgresExecutionStore,
)
from app.experiments.runner import (
    ExamplesStillLeasedError,
    ExperimentAlreadyFinishedError,
    ExperimentRunner,
)
from app.models.entities import EvaluationResult, Experiment, ExperimentResult

TASK_ID = "task-lease-test"


@pytest.fixture
def running(make_user, make_project, make_version, make_experiment, db):
    project = make_project(make_user())
    version = make_version(project, questions=("q1", "q2", "q3"))
    experiment = make_experiment(project, version, status="queued", task_id=TASK_ID)

    return experiment, list(version.examples)


class CountingAdapter(ModelAdapter):

    def __init__(self, delay: float = 0.0):
        self.delay = delay
        self.prompts: list[str] = []
        self.lock = threading.Lock()

    def generate(self, request: ModelRequest) -> ModelResponse:
        with self.lock:
            self.prompts.append(request.prompt)

        if self.delay:
            threading.Event().wait(self.delay)

        return ModelResponse(output=f"answer {request.prompt}")


def make_runner(db, adapter, **kwargs):
    registry = EvaluatorRegistry()
    registry.register(ExactMatchEvaluator())

    return ExperimentRunner(
        db=db,
        model_adapter=adapter,
        evaluation_bridge=ExperimentEvaluationBridge(EvaluationEngine(registry)),
        **kwargs,
    )


def results_of(db, experiment) -> list[ExperimentResult]:
    db.expire_all()
    return list(
        db.scalars(
            select(ExperimentResult).where(
                ExperimentResult.experiment_id == experiment.id
            )
        )
    )


# --- Store -----------------------------------------------------------


def test_only_one_store_acquires_an_example(session_factory, running):
    experiment, examples = running

    with session_factory() as a, session_factory() as b:
        first = PostgresExecutionStore(a, lease_seconds=600)
        second = PostgresExecutionStore(b, lease_seconds=600)

        assert first.acquire(experiment.id, examples[0].id) is not None
        assert second.acquire(experiment.id, examples[0].id) is None


def test_concurrent_acquires_grant_exactly_one_lease(session_factory, running):
    experiment, examples = running
    granted = []
    barrier = threading.Barrier(8)

    def acquire():
        with session_factory() as db:
            barrier.wait()
            lease = PostgresExecutionStore(db, lease_seconds=600).acquire(
                experiment.id,
                examples[0].id,
            )
            granted.append(lease is not None)

    threads = [threading.Thread(target=acquire) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert granted.count(True) == 1


def test_expired_lease_is_taken_over_and_old_holder_is_locked_out(db, running):
    experiment, examples = running
    store = PostgresExecutionStore(db, lease_seconds=600)

    stale = store.acquire(experiment.id, examples[0].id)

    db.execute(
        update(ExperimentResult)
        .where(ExperimentResult.id == stale.result_id)
        .values(lease_expires_at=func.now() - timedelta(seconds=1))
    )
    db.commit()

    fresh = store.acquire(experiment.id, examples[0].id)

    assert fresh is not None
    assert fresh.result_id == stale.result_id
    assert fresh.attempt_count == 2

    with pytest.raises(LeaseLostError):
        store.save_output(
            stale,
            output="late",
            latency_ms=1,
            input_tokens=None,
            output_tokens=None,
            estimated_cost=None,
        )

    with pytest.raises(LeaseLostError):
        store.complete(
            stale,
            experiment_id=experiment.id,
            outcomes=[{"evaluator_name": "exact_match", "score": 1.0}],
            evaluation_status="completed",
        )

    [result] = results_of(db, experiment)
    assert result.generated_output is None
    assert db.scalar(
        select(func.count(EvaluationResult.id)).where(
            EvaluationResult.experiment_result_id == result.id
        )
    ) == 0


def test_finished_example_is_never_leased_again(db, running):
    experiment, examples = running
    store = PostgresExecutionStore(db, lease_seconds=600)

    lease = store.acquire(experiment.id, examples[0].id)
    store.complete(
        lease,
        experiment_id=experiment.id,
        outcomes=[],
        evaluation_status="completed",
    )

    assert store.acquire(experiment.id, examples[0].id) is None


# --- Runner ----------------------------------------------------------


def test_duplicate_delivery_does_not_duplicate_results(db, running):
    experiment, examples = running
    adapter = CountingAdapter()

    make_runner(db, adapter).run(experiment.id, TASK_ID)

    # A second delivery of the same task finds nothing to do.
    with pytest.raises(ExperimentAlreadyFinishedError):
        make_runner(db, adapter).run(experiment.id, TASK_ID)

    results = results_of(db, experiment)
    assert len(results) == 3
    assert {r.status for r in results} == {"completed"}
    assert sorted(adapter.prompts) == ["q1", "q2", "q3"]

    db.refresh(experiment)
    assert experiment.status == "completed"
    assert experiment.processed_examples == 3


def test_concurrent_deliveries_call_the_model_once_per_example(
    session_factory,
    running,
):
    experiment, _ = running
    adapter = CountingAdapter(delay=0.05)
    outcomes = []

    def deliver():
        with session_factory() as db:
            try:
                summary = make_runner(db, adapter).run(experiment.id, TASK_ID)
                outcomes.append(summary["status"])
            except (ExamplesStillLeasedError, ExperimentAlreadyFinishedError) as exc:
                outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=deliver) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # Each example reached the model exactly once across the
    # three concurrent deliveries.
    assert sorted(adapter.prompts) == ["q1", "q2", "q3"]

    with session_factory() as db:
        results = results_of(db, experiment)
        assert len(results) == 3
        assert {r.status for r in results} == {"completed"}

        final = db.get(Experiment, experiment.id)
        # Whichever delivery finished last finalized it, with
        # counters recomputed from the results.
        assert final.status == "completed"
        assert final.processed_examples == 3
        assert final.successful_examples == 3

    assert "completed" in outcomes


def test_crashed_worker_example_is_resumed_from_its_checkpoint(db, running):
    experiment, examples = running
    store = PostgresExecutionStore(db, lease_seconds=600)

    # A worker leased q1, saved its output, then died.
    experiment.status = "running"
    experiment.total_examples = 3
    db.commit()
    lease = store.acquire(experiment.id, examples[0].id)
    store.save_output(
        lease,
        output=f"answer {examples[0].input['question']}",
        latency_ms=5,
        input_tokens=1,
        output_tokens=1,
        estimated_cost=0.0,
    )
    db.execute(
        update(ExperimentResult)
        .where(ExperimentResult.id == lease.result_id)
        .values(lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    )
    db.commit()

    adapter = CountingAdapter()
    make_runner(db, adapter).run(experiment.id, TASK_ID)

    # q1 was evaluated from its saved output; only q2 and q3 were
    # sent to the model.
    assert sorted(adapter.prompts) == sorted(
        e.input["question"] for e in examples[1:]
    )

    q1 = next(r for r in results_of(db, experiment) if r.id == lease.result_id)
    assert q1.status == "completed"
    assert q1.attempt_count == 2


def test_unfinished_examples_held_elsewhere_delay_finalizing(db, running):
    experiment, examples = running
    other_worker = PostgresExecutionStore(db, lease_seconds=600)

    experiment.status = "running"
    experiment.total_examples = 3
    db.commit()
    other_worker.acquire(experiment.id, examples[2].id)

    with pytest.raises(ExamplesStillLeasedError) as exc_info:
        make_runner(db, CountingAdapter()).run(experiment.id, TASK_ID)

    assert exc_info.value.unfinished == 1
    # Retry once the other lease could have expired.
    assert 590 <= exc_info.value.retry_after_seconds <= 610

    db.refresh(experiment)
    assert experiment.status == "running"
