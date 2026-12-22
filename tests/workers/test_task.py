"""
The execute_experiment Celery task, run in-process with apply().

The runner and session are mocked: these tests cover the task's
wiring (trace propagation, retry and failure handling), not
experiment execution. They do not test real worker-process loss,
which needs a running worker and broker.
"""

from unittest.mock import MagicMock, patch

import pytest
from celery.exceptions import Retry
from opentelemetry.propagate import inject
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from sqlalchemy.exc import OperationalError

from app.workers import tasks


EXPERIMENT_ID = "6f1c5c8e-2f0b-4a4e-9a51-1c0b7c1d2e3f"


@pytest.fixture
def runner():
    runner = MagicMock()
    runner.run.return_value = {"status": "completed"}

    with (
        patch.object(tasks, "ExperimentRunner", return_value=runner),
        patch.object(tasks, "SessionLocal"),
        patch.object(tasks, "LiteLLMAdapter"),
        patch.object(tasks, "create_evaluation_engine"),
    ):
        yield runner


@pytest.fixture
def spans():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    with patch.object(tasks, "tracer", provider.get_tracer("test")):
        yield exporter, provider


def test_task_runs_the_experiment_with_its_own_task_id(runner):
    tasks.execute_experiment.apply(
        args=[EXPERIMENT_ID],
        task_id="task-1",
    )

    kwargs = runner.run.call_args.kwargs
    assert str(kwargs["experiment_id"]) == EXPERIMENT_ID
    assert kwargs["task_id"] == "task-1"


def test_worker_span_continues_the_api_trace(runner, spans):
    exporter, provider = spans

    with provider.get_tracer("api").start_as_current_span(
        "experiment.schedule"
    ) as api_span:
        trace_context = {}
        inject(trace_context)

    tasks.execute_experiment.apply(
        args=[EXPERIMENT_ID],
        kwargs={"trace_context": trace_context},
        task_id="task-1",
    )

    [worker_span] = [
        span
        for span in exporter.get_finished_spans()
        if span.name == "experiment.execute"
    ]
    api_context = api_span.get_span_context()

    assert worker_span.context.trace_id == api_context.trace_id
    assert worker_span.parent.span_id == api_context.span_id
    assert worker_span.attributes["celery.task_id"] == "task-1"


def test_database_errors_are_retried(runner):
    runner.run.side_effect = OperationalError("select", {}, Exception())

    with (
        patch.object(tasks, "mark_experiment_failed") as mark_failed,
        patch.object(
            tasks.execute_experiment,
            "retry",
            side_effect=Retry(),
        ) as retry,
    ):
        with pytest.raises(Retry):
            tasks.execute_experiment.apply(
                args=[EXPERIMENT_ID],
                task_id="task-1",
                throw=True,
            )

    retry.assert_called_once()
    mark_failed.assert_not_called()


def test_other_errors_mark_the_owned_experiment_failed(runner):
    runner.run.side_effect = RuntimeError("boom")

    with patch.object(tasks, "mark_experiment_failed") as mark_failed:
        result = tasks.execute_experiment.apply(
            args=[EXPERIMENT_ID],
            task_id="task-1",
        )

    assert result.failed()
    kwargs = mark_failed.call_args.kwargs
    assert str(kwargs["experiment_id"]) == EXPERIMENT_ID
    assert kwargs["task_id"] == "task-1"


def test_task_is_registered_under_its_public_name():
    from app.workers.celery_app import celery_app

    assert "evalforge.execute_experiment" in celery_app.tasks


# --- Retries and duplicate deliveries --------------------------------


def test_examples_leased_elsewhere_retry_after_the_lease(runner):
    from app.experiments.runner import ExamplesStillLeasedError

    runner.run.side_effect = ExamplesStillLeasedError(2, 120.0)

    with (
        patch.object(tasks, "mark_experiment_failed") as mark_failed,
        patch.object(
            tasks.execute_experiment,
            "retry",
            side_effect=Retry(),
        ) as retry,
    ):
        with pytest.raises(Retry):
            tasks.execute_experiment.apply(
                args=[EXPERIMENT_ID],
                task_id="task-1",
                throw=True,
            )

    kwargs = retry.call_args.kwargs
    assert kwargs["countdown"] == 120.0
    assert kwargs["kwargs"]["lease_waits"] == 1
    # Waiting on leases does not use up the infrastructure retries.
    assert kwargs["kwargs"]["infrastructure_retries"] == 0
    mark_failed.assert_not_called()


def test_infrastructure_retries_are_bounded(runner):
    runner.run.side_effect = OperationalError("select", {}, Exception())

    with patch.object(tasks, "mark_experiment_failed") as mark_failed:
        result = tasks.execute_experiment.apply(
            args=[EXPERIMENT_ID],
            kwargs={
                "infrastructure_retries": tasks.MAX_INFRASTRUCTURE_RETRIES,
            },
            task_id="task-1",
        )

    assert result.failed()
    mark_failed.assert_called_once()


def test_retry_delay_backs_off_exponentially_with_jitter():
    for retries in range(5):
        ceiling = min(
            tasks.INFRASTRUCTURE_RETRY_BASE_SECONDS * 2 ** retries,
            tasks.INFRASTRUCTURE_RETRY_MAX_SECONDS,
        )
        delay = tasks.infrastructure_retry_delay(retries)

        assert ceiling / 2 <= delay <= ceiling


def test_duplicate_delivery_of_a_finished_experiment_is_a_no_op(runner):
    from app.experiments.runner import ExperimentAlreadyFinishedError

    runner.run.side_effect = ExperimentAlreadyFinishedError("completed")

    with patch.object(tasks, "mark_experiment_failed") as mark_failed:
        result = tasks.execute_experiment.apply(
            args=[EXPERIMENT_ID],
            task_id="task-1",
        )

    assert result.successful()
    mark_failed.assert_not_called()


def test_request_id_from_scheduling_is_set_while_the_task_runs(runner):
    from app.core.request_context import request_id_var

    seen = []

    def run(**_kwargs):
        seen.append(request_id_var.get())
        return {"status": "completed"}

    runner.run.side_effect = run

    tasks.execute_experiment.apply(
        args=[EXPERIMENT_ID],
        kwargs={"request_id": "req-42"},
        task_id="task-1",
    )

    # Every worker log record carries the scheduling request's ID.
    assert seen == ["req-42"]
    assert request_id_var.get() is None
