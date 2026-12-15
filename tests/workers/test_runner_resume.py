"""
Claiming, resuming and finalizing experiments in ExperimentRunner.

The session is an in-memory fake that returns rows by the entity
a query selects. It does not evaluate WHERE clauses, so each test
uses a single experiment. These tests check the runner's
decisions; they are not a substitute for a PostgreSQL
integration test of locking and constraints.
"""

import uuid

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
    ExperimentClaimError,
    ExperimentExecutionError,
    ExperimentRunner,
)
from app.models.entities import (
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
)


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
            ExperimentResult: list(results),
        }
        self.evaluations: list[EvaluationResult] = []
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

    def add(self, instance):
        if isinstance(instance, ExperimentResult):
            self.rows[ExperimentResult].append(instance)
        elif isinstance(instance, EvaluationResult):
            self.evaluations.append(instance)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def refresh(self, instance):
        if getattr(instance, "id", None) is None:
            instance.id = uuid.uuid4()

    @property
    def results(self) -> list[ExperimentResult]:
        return self.rows[ExperimentResult]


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
    return ExperimentResult(
        id=uuid.uuid4(),
        experiment_id=experiment.id,
        dataset_example_id=example.id,
        status=status,
        generated_output=output,
    )


def make_runner(session, adapter) -> ExperimentRunner:
    registry = EvaluatorRegistry()
    registry.register(ExactMatchEvaluator())

    return ExperimentRunner(
        db=session,
        model_adapter=adapter,
        evaluation_bridge=ExperimentEvaluationBridge(
            EvaluationEngine(registry)
        ),
    )


def run(session, adapter, experiment):
    return make_runner(session, adapter).run(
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
    assert checkpoint.status == "completed"
    assert [e.experiment_result_id for e in session.evaluations] == [
        checkpoint.id
    ]
    assert experiment.successful_examples == 1


def test_evaluation_failure_marks_the_saved_result_failed():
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
