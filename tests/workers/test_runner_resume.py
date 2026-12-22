"""
Claiming, resuming and finalizing experiments in ExperimentRunner.

The session is an in-memory fake that returns rows by the entity
a query selects; it serves only the claim. Results go through
InMemoryExecutionStore, which follows the lease rules of the
PostgreSQL store. These tests check the runner's decisions; the
PostgreSQL store's locking and atomicity are tested in
tests/integration.
"""

import uuid
from datetime import datetime, timezone

import pytest

from app.adapters.base import (
    ModelAdapter,
    ModelRequest,
    ModelResponse,
)
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)
from app.evaluation.registry import EvaluatorRegistry
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.runner import (
    ExamplesStillLeasedError,
    ExperimentAlreadyFinishedError,
    ExperimentClaimError,
    ExperimentExecutionError,
    ExperimentRunner,
)
from app.evaluation.evaluators.base import BaseEvaluator
from app.models.entities import (
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
)
from tests.fakes import InMemoryExecutionStore


TASK_ID = "task-1"


class CountingAdapter(ModelAdapter):

    def __init__(self, *, fail_on: set[str] = frozenset()):
        self.fail_on = fail_on
        self.questions: list[str] = []

    def generate(self, request: ModelRequest) -> ModelResponse:
        question = request.prompt
        self.questions.append(question)

        if question in self.fail_on:
            raise RuntimeError(f"provider error for {question}")

        return ModelResponse(output=f"answer {question}")


class ScalarResult:

    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return list(self.rows)


class FakeSession:

    def __init__(self, *, experiment, examples, results=()):
        self.rows = {
            Experiment: [experiment],
            DatasetVersion: [
                DatasetVersion(id=experiment.dataset_version_id)
            ],
            DatasetExample: list(examples),
        }
        self.store = InMemoryExecutionStore(experiment, list(results))
        self.commits = 0
        self.rollbacks = 0

    def _rows(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        return self.rows.get(entity, [])

    def scalar(self, statement):
        rows = self._rows(statement)
        return rows[0] if rows else None

    def scalars(self, statement):
        return ScalarResult(self._rows(statement))

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def refresh(self, instance):
        pass

    @property
    def results(self) -> list[ExperimentResult]:
        return list(self.store.results.values())

    @property
    def evaluations(self) -> list[EvaluationResult]:
        return self.store.evaluations


def make_experiment(
    *,
    status="queued",
    task_id=TASK_ID,
    **counters,
) -> Experiment:
    return Experiment(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        dataset_version_id=uuid.uuid4(),
        status=status,
        celery_task_id=task_id,
        prompt_template="{{ question }}",
        model_provider="anthropic",
        model_name="claude-opus-5-5",
        model_parameters={},
        evaluator_config={"evaluators": [{"name": "exact_match"}]},
        total_examples=counters.get("total", 0),
        processed_examples=counters.get("processed", 0),
        successful_examples=counters.get("successful", 0),
        failed_examples=counters.get("failed", 0),
    )


def make_examples(*questions: str) -> list[DatasetExample]:
    return [
        DatasetExample(
            id=uuid.uuid4(),
            input={"question": question},
            reference_answer=f"answer {question}",
        )
        for question in questions
    ]


def make_result(experiment, example, *, status, output=None):
    """
    A result left by an earlier attempt. One with an output had
    its model output saved (a checkpoint); its worker is gone, so
    it holds no lease.
    """

    return ExperimentResult(
        id=uuid.uuid4(),
        experiment_id=experiment.id,
        dataset_example_id=example.id,
        status=status,
        generated_output=output,
        model_completed_at=(
            datetime.now(timezone.utc) if output is not None else None
        ),
        attempt_count=1,
    )


class BrokenEvaluator(BaseEvaluator):
    name = "broken"

    def evaluate(self, data):
        raise RuntimeError("embedding service unavailable")


def make_runner(session, adapter, **kwargs) -> ExperimentRunner:
    registry = EvaluatorRegistry()
    registry.register(ExactMatchEvaluator())
    registry.register(BrokenEvaluator())

    return ExperimentRunner(
        db=session,
        model_adapter=adapter,
        evaluation_bridge=ExperimentEvaluationBridge(
            EvaluationEngine(registry)
        ),
        store=session.store,
        **kwargs,
    )


def run(session, adapter, experiment, **kwargs):
    return make_runner(session, adapter, **kwargs).run(
        experiment_id=experiment.id,
        task_id=TASK_ID,
    )


# --- Fresh execution -------------------------------------------------


def test_queued_experiment_runs_to_completion():
    experiment = make_experiment()
    examples = make_examples("q1", "q2", "q3")
    session = FakeSession(experiment=experiment, examples=examples)
    adapter = CountingAdapter()

    summary = run(session, adapter, experiment)

    assert adapter.questions == ["q1", "q2", "q3"]
    assert experiment.status == "completed"
    assert experiment.started_at is not None
    assert experiment.completed_at is not None
    assert experiment.total_examples == 3
    assert experiment.processed_examples == 3
    assert experiment.successful_examples == 3
    assert experiment.failed_examples == 0
    assert len(session.results) == 3
    assert {r.status for r in session.results} == {"completed"}
    assert summary["status"] == "completed"


def test_failed_example_is_recorded_and_counted():
    experiment = make_experiment()
    examples = make_examples("q1", "q2", "q3")
    session = FakeSession(experiment=experiment, examples=examples)
    adapter = CountingAdapter(fail_on={"q2"})

    run(session, adapter, experiment)

    assert experiment.status == "completed_with_errors"
    assert experiment.processed_examples == 3
    assert experiment.successful_examples == 2
    assert experiment.failed_examples == 1

    [failed] = [r for r in session.results if r.status == "failed"]
    assert failed.dataset_example_id == examples[1].id
    assert "provider error for q2" in failed.error


def test_every_example_failing_fails_the_experiment():
    experiment = make_experiment()
    examples = make_examples("q1", "q2")
    session = FakeSession(experiment=experiment, examples=examples)
    adapter = CountingAdapter(fail_on={"q1", "q2"})

    run(session, adapter, experiment)

    assert experiment.status == "failed"
    assert experiment.failed_examples == 2
    assert experiment.successful_examples == 0


# --- Resuming after redelivery ---------------------------------------


def test_redelivered_task_skips_completed_examples():
    # Simulates the state after a worker was lost having
    # finished one example of three.
    experiment = make_experiment(
        status="running",
        total=3,
        processed=1,
        successful=1,
    )
    examples = make_examples("q1", "q2", "q3")
    done = make_result(
        experiment,
        examples[0],
        status="completed",
        output="answer q1",
    )
    session = FakeSession(
        experiment=experiment,
        examples=examples,
        results=[done],
    )
    adapter = CountingAdapter()

    run(session, adapter, experiment)

    # Only the unfinished examples reach the model: across both
    # attempts, each example is sent to the model exactly once.
    assert adapter.questions == ["q2", "q3"]
    assert len(session.results) == 3
    assert done.status == "completed"
    assert experiment.status == "completed"
    assert experiment.total_examples == 3
    assert experiment.processed_examples == 3
    assert experiment.successful_examples == 3
    assert experiment.failed_examples == 0


def test_redelivered_task_does_not_retry_failed_examples():
    experiment = make_experiment(
        status="running",
        total=2,
        processed=1,
        failed=1,
    )
    examples = make_examples("q1", "q2")
    failed = make_result(experiment, examples[0], status="failed")
    session = FakeSession(
        experiment=experiment,
        examples=examples,
        results=[failed],
    )
    adapter = CountingAdapter()

    run(session, adapter, experiment)

    assert adapter.questions == ["q2"]
    assert experiment.status == "completed_with_errors"
    assert experiment.processed_examples == 2
    assert experiment.failed_examples == 1


def test_saved_output_is_evaluated_without_calling_the_model_again():
    # The worker was lost after saving the model output but
    # before evaluation finished.
    experiment = make_experiment(status="running", total=1)
    [example] = make_examples("q1")
    checkpoint = make_result(
        experiment,
        example,
        status="running",
        output="answer q1",
    )
    session = FakeSession(
        experiment=experiment,
        examples=[example],
        results=[checkpoint],
    )
    adapter = CountingAdapter()

    run(session, adapter, experiment)

    assert adapter.questions == []
    # The checkpoint row is completed in place: no second row
    # (which the unique constraint would reject).
    assert session.results == [checkpoint]
    assert checkpoint.attempt_count == 2
    assert checkpoint.status == "completed"
    assert [e.experiment_result_id for e in session.evaluations] == [
        checkpoint.id
    ]
    assert experiment.successful_examples == 1


def test_evaluation_error_marks_the_saved_result_failed():
    experiment = make_experiment()
    [example] = make_examples("q1")
    # An unknown evaluator makes evaluation raise after the
    # model output has been saved.
    experiment.evaluator_config = {
        "evaluators": [{"name": "no_such_evaluator"}]
    }
    session = FakeSession(experiment=experiment, examples=[example])
    adapter = CountingAdapter()

    run(session, adapter, experiment)

    [result] = session.results
    assert result.status == "failed"
    assert result.generated_output == "answer q1"
    assert experiment.failed_examples == 1


# --- Claim rules -----------------------------------------------------


def test_a_different_task_cannot_claim_the_experiment():
    experiment = make_experiment(task_id="someone-else")
    session = FakeSession(
        experiment=experiment,
        examples=make_examples("q1"),
    )
    adapter = CountingAdapter()

    with pytest.raises(ExperimentClaimError, match="does not own"):
        run(session, adapter, experiment)

    assert experiment.status == "queued"
    assert adapter.questions == []


def test_a_different_task_cannot_take_over_a_running_experiment():
    experiment = make_experiment(
        status="running",
        task_id="someone-else",
    )
    session = FakeSession(
        experiment=experiment,
        examples=make_examples("q1"),
    )
    adapter = CountingAdapter()

    with pytest.raises(ExperimentClaimError):
        run(session, adapter, experiment)

    assert adapter.questions == []


@pytest.mark.parametrize(
    "status",
    ["pending", "completed", "completed_with_errors", "failed"],
)
def test_only_queued_or_running_experiments_execute(status):
    experiment = make_experiment(status=status)
    session = FakeSession(
        experiment=experiment,
        examples=make_examples("q1"),
    )
    adapter = CountingAdapter()

    with pytest.raises(ExperimentClaimError, match=status):
        run(session, adapter, experiment)

    assert experiment.status == status
    assert adapter.questions == []


def test_empty_dataset_is_rejected_before_running():
    experiment = make_experiment()
    session = FakeSession(experiment=experiment, examples=[])

    with pytest.raises(ExperimentExecutionError, match="no examples"):
        run(session, CountingAdapter(), experiment)

    assert experiment.status == "queued"
    assert session.rollbacks == 1


def test_already_finished_experiment_is_reported_as_such():
    experiment = make_experiment(status="completed")
    session = FakeSession(
        experiment=experiment,
        examples=make_examples("q1"),
    )

    with pytest.raises(ExperimentAlreadyFinishedError):
        run(session, CountingAdapter(), experiment)


# --- Evaluator failures ----------------------------------------------


def test_evaluator_failure_keeps_the_output_and_completes_the_example():
    experiment = make_experiment()
    experiment.evaluator_config = {
        "evaluators": [{"name": "exact_match"}, {"name": "broken"}]
    }
    [example] = make_examples("q1")
    session = FakeSession(experiment=experiment, examples=[example])

    run(session, CountingAdapter(), experiment)

    result = session.store.result_for(example)
    assert result.status == "completed"
    assert result.generated_output == "answer q1"
    assert result.evaluation_status == "completed_with_errors"

    by_name = {e.evaluator_name: e for e in session.evaluations}
    assert by_name["exact_match"].passed is True
    assert by_name["broken"].score is None
    assert by_name["broken"].details["evaluation_failed"] is True
    assert "embedding service" in by_name["broken"].details["error"]

    # A model that answered is not a failed example.
    assert experiment.status == "completed"
    assert experiment.failed_examples == 0


def test_successful_evaluation_is_marked_completed():
    experiment = make_experiment()
    [example] = make_examples("q1")
    session = FakeSession(experiment=experiment, examples=[example])

    run(session, CountingAdapter(), experiment)

    assert session.store.result_for(example).evaluation_status == "completed"


# --- Leases ----------------------------------------------------------


def test_example_leased_by_another_worker_is_not_executed():
    experiment = make_experiment()
    examples = make_examples("q1", "q2")
    session = FakeSession(experiment=experiment, examples=examples)
    session.store.take_lease_elsewhere(examples[1])
    adapter = CountingAdapter()

    with pytest.raises(ExamplesStillLeasedError) as exc_info:
        run(session, adapter, experiment)

    # q2 is left to the worker holding it, and the experiment is
    # not finalized while it runs.
    assert adapter.questions == ["q1"]
    assert exc_info.value.unfinished == 1
    assert experiment.status == "running"
    assert experiment.completed_at is None


def test_expired_lease_is_taken_over():
    experiment = make_experiment(status="running", total=1)
    [example] = make_examples("q1")
    session = FakeSession(experiment=experiment, examples=[example])
    session.store.take_lease_elsewhere(example, expires_in=-1)
    adapter = CountingAdapter()

    run(session, adapter, experiment)

    result = session.store.result_for(example)
    assert adapter.questions == ["q1"]
    assert result.status == "completed"
    assert result.attempt_count == 2
    assert experiment.status == "completed"


def test_example_exceeding_its_attempts_is_failed_without_a_model_call():
    experiment = make_experiment(status="running", total=1)
    [example] = make_examples("q1")
    crashed = make_result(experiment, example, status="running")
    crashed.attempt_count = 3
    session = FakeSession(
        experiment=experiment,
        examples=[example],
        results=[crashed],
    )
    adapter = CountingAdapter()

    run(session, adapter, experiment, max_example_attempts=3)

    assert adapter.questions == []
    assert crashed.status == "failed"
    assert "started 3 times" in crashed.error
    assert experiment.status == "failed"


def test_work_is_discarded_when_the_lease_is_lost():
    experiment = make_experiment()
    [example] = make_examples("q1")
    session = FakeSession(experiment=experiment, examples=[example])
    store = session.store

    class SlowAdapter(CountingAdapter):
        def generate(self, request):
            # Meanwhile the lease expires and another worker
            # takes the example over.
            store.result_for(example).lease_token = "another-worker"
            return super().generate(request)

    with pytest.raises(ExamplesStillLeasedError):
        run(session, SlowAdapter(), experiment)

    result = store.result_for(example)
    # The slow worker wrote nothing and counted nothing.
    assert result.generated_output is None
    assert result.status == "running"
    assert experiment.processed_examples == 0


# --- Limits ----------------------------------------------------------


def test_prompt_over_the_size_limit_fails_the_example():
    experiment = make_experiment()
    [example] = make_examples("x" * 50)
    session = FakeSession(experiment=experiment, examples=[example])
    adapter = CountingAdapter()

    run(session, adapter, experiment, max_prompt_characters=10)

    result = session.store.result_for(example)
    assert adapter.questions == []
    assert result.status == "failed"
    assert "limit is 10" in result.error
