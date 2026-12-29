"""
Test doubles shared by unit tests.

InMemoryExecutionStore follows the same rules as
PostgresExecutionStore (leases, conditional writes, finalizing
from results) on plain objects, so the runner's decisions can be
tested without a database. The PostgreSQL implementation itself,
including its atomicity under concurrency, is tested against a
real database in tests/integration.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.experiments.execution_store import (
    TERMINAL_RESULT_STATUSES,
    FinalizeOutcome,
    Lease,
    LeaseLostError,
    final_status,
)
from app.models.entities import EvaluationResult, Experiment, ExperimentResult


class InMemoryExecutionStore:

    def __init__(
        self,
        experiment: Experiment,
        results: tuple[ExperimentResult, ...] | list[ExperimentResult] = (),
        *,
        lease_seconds: int = 600,
    ):
        self.experiment = experiment
        self.results: dict[uuid.UUID, ExperimentResult] = {
            result.dataset_example_id: result for result in results
        }
        self.evaluations: list[EvaluationResult] = []
        self.lease = timedelta(seconds=lease_seconds)
        self.now = datetime.now(timezone.utc)

    # --- helpers for tests ---------------------------------------

    def result_for(self, example) -> ExperimentResult:
        return self.results[example.id]

    def take_lease_elsewhere(self, example, *, expires_in: int = 600) -> None:
        """Simulate another worker holding the example."""

        result = self.results.get(example.id) or ExperimentResult(
            id=uuid.uuid4(),
            experiment_id=self.experiment.id,
            dataset_example_id=example.id,
            attempt_count=1,
        )
        result.status = "running"
        result.lease_token = "another-worker"
        result.lease_expires_at = self.now + timedelta(seconds=expires_in)
        self.results[example.id] = result

    # --- ExecutionStore ------------------------------------------

    def acquire(self, experiment_id, example_id) -> Lease | None:
        result = self.results.get(example_id)

        if result is None:
            result = ExperimentResult(
                id=uuid.uuid4(),
                experiment_id=experiment_id,
                dataset_example_id=example_id,
                attempt_count=0,
            )
            self.results[example_id] = result

        else:
            if result.status in TERMINAL_RESULT_STATUSES:
                return None

            if (
                result.lease_expires_at is not None
                and result.lease_expires_at >= self.now
            ):
                return None

        token = uuid.uuid4().hex
        result.status = "running"
        result.lease_token = token
        result.lease_expires_at = self.now + self.lease
        result.attempt_count = (result.attempt_count or 0) + 1

        return Lease(
            result_id=result.id,
            token=token,
            attempt_count=result.attempt_count,
            model_completed=result.model_completed_at is not None,
            generated_output=result.generated_output,
            retrieved_contexts=result.retrieved_contexts,
        )

    def _owned(self, lease: Lease) -> ExperimentResult:
        for result in self.results.values():
            if (
                result.id == lease.result_id
                and result.lease_token == lease.token
                and result.status == "running"
            ):
                return result

        raise LeaseLostError("The example's lease was lost.")

    def save_output(
        self,
        lease: Lease,
        *,
        output: str | None,
        latency_ms: int,
        input_tokens,
        output_tokens,
        estimated_cost,
        retrieved_contexts=None,
    ) -> None:
        result = self._owned(lease)
        result.generated_output = output
        result.retrieved_contexts = retrieved_contexts
        result.latency_ms = latency_ms
        result.input_tokens = input_tokens
        result.output_tokens = output_tokens
        result.estimated_cost = estimated_cost
        result.model_completed_at = self.now
        result.lease_expires_at = self.now + self.lease

    def complete(
        self,
        lease: Lease,
        *,
        experiment_id,
        outcomes: list[dict[str, Any]],
        evaluation_status: str,
    ) -> None:
        result = self._owned(lease)
        result.status = "completed"
        result.evaluation_status = evaluation_status
        result.lease_token = None
        result.lease_expires_at = None

        for outcome in outcomes:
            self.evaluations.append(
                EvaluationResult(
                    experiment_result_id=result.id,
                    evaluator_name=outcome["evaluator_name"],
                    score=outcome.get("score"),
                    passed=outcome.get("passed"),
                    explanation=outcome.get("explanation"),
                    details=outcome.get("details") or {},
                )
            )

        self._count(succeeded=True)

    def fail(self, lease: Lease, *, experiment_id, error: str) -> None:
        result = self._owned(lease)
        result.status = "failed"
        result.error = error[:4000]
        result.lease_token = None
        result.lease_expires_at = None

        self._count(succeeded=False)

    def _count(self, *, succeeded: bool) -> None:
        experiment = self.experiment
        experiment.processed_examples = (experiment.processed_examples or 0) + 1

        if succeeded:
            experiment.successful_examples = (
                (experiment.successful_examples or 0) + 1
            )
        else:
            experiment.failed_examples = (experiment.failed_examples or 0) + 1

    def finalize(self, experiment_id, task_id) -> FinalizeOutcome:
        experiment = self.experiment

        if experiment.celery_task_id != task_id or experiment.status != "running":
            return FinalizeOutcome(status=experiment.status)

        statuses = [result.status for result in self.results.values()]
        successful = statuses.count("completed")
        failed = statuses.count("failed")
        unfinished = experiment.total_examples - successful - failed

        if unfinished > 0:
            return FinalizeOutcome(
                status=None,
                unfinished_examples=unfinished,
                retry_after_seconds=30,
            )

        experiment.processed_examples = successful + failed
        experiment.successful_examples = successful
        experiment.failed_examples = failed
        experiment.status = final_status(successful=successful, failed=failed)
        experiment.completed_at = datetime.now(timezone.utc)

        return FinalizeOutcome(status=experiment.status)
