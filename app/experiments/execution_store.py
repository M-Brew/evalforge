"""
Per-example execution state: leases, checkpoints and results.

Why leases
----------

Celery delivers a task at least once. The outbox can publish an
event twice, and Redis redelivers a task whose worker is lost.
Two workers can therefore run the same experiment at once, with
the same task ID. A unique constraint on (experiment, example)
stops duplicate *rows*, but not duplicate *model calls*.

So before calling the model, a worker takes a lease on the
example: one atomic statement that creates the example's result
row, or takes over an existing one, only if the example is not
finished and no other worker holds an unexpired lease. A worker
that does not get the lease skips the example.

Every later write is conditional on the worker still holding its
lease (its random lease token). If a slow worker's lease expired
and another worker took the example over, the slow worker's
writes match no row; it discards its work (LeaseLostError).

What leases cannot do
---------------------

If a worker dies after the provider processed a request but
before the output was saved, the model is called again when the
lease expires. That cannot be prevented by the application
alone. attempt_count records it, and max_example_attempts bounds
it.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.entities import (
    EvaluationResult,
    Experiment,
    ExperimentResult,
)

TERMINAL_RESULT_STATUSES = ("completed", "failed")

MAX_ERROR_LENGTH = 4000

# Delay before a task retries when examples are still leased by
# another worker and no expiry time is known.
DEFAULT_RETRY_AFTER_SECONDS = 30


class LeaseLostError(Exception):
    """The lease expired and another worker took the example."""


@dataclass(frozen=True)
class Lease:
    result_id: UUID
    token: str
    attempt_count: int
    # Saved by an earlier attempt; evaluated again without
    # calling the model (or endpoint).
    model_completed: bool
    generated_output: str | None
    # The passages an endpoint target returned, if saved.
    retrieved_contexts: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class FinalizeOutcome:
    # The experiment's status after the call. None if it was not
    # finalized because examples are unfinished.
    status: str | None
    unfinished_examples: int = 0
    retry_after_seconds: float = 0.0


class ExecutionStore(Protocol):

    def acquire(self, experiment_id: UUID, example_id: UUID) -> Lease | None:
        ...

    def save_output(
        self,
        lease: Lease,
        *,
        output: str | None,
        latency_ms: int,
        input_tokens: int | None,
        output_tokens: int | None,
        estimated_cost: float | None,
        retrieved_contexts: list[dict[str, Any]] | None = None,
    ) -> None:
        ...

    def complete(
        self,
        lease: Lease,
        *,
        experiment_id: UUID,
        outcomes: list[dict[str, Any]],
        evaluation_status: str,
    ) -> None:
        ...

    def fail(
        self,
        lease: Lease,
        *,
        experiment_id: UUID,
        error: str,
    ) -> None:
        ...

    def finalize(self, experiment_id: UUID, task_id: str) -> FinalizeOutcome:
        ...


def final_status(*, successful: int, failed: int) -> str:
    if failed == 0:
        return "completed"

    if successful > 0:
        return "completed_with_errors"

    return "failed"


class PostgresExecutionStore:
    """ExecutionStore backed by PostgreSQL. Each method commits."""

    def __init__(self, db: Session, *, lease_seconds: int):
        self.db = db
        self.lease = timedelta(seconds=lease_seconds)

    def acquire(self, experiment_id: UUID, example_id: UUID) -> Lease | None:
        """
        Take the example's lease, or return None if it is finished
        or another worker holds an unexpired lease.

        Uses the database clock throughout, so workers with
        skewed clocks agree on when a lease expires.
        """

        token = uuid4().hex
        expires_at = func.now() + self.lease

        statement = pg_insert(ExperimentResult).values(
            id=uuid4(),
            experiment_id=experiment_id,
            dataset_example_id=example_id,
            status="running",
            lease_token=token,
            lease_expires_at=expires_at,
            attempt_count=1,
            execution_started_at=func.now(),
        )

        statement = statement.on_conflict_do_update(
            constraint="uq_experiment_example_result",
            set_={
                "status": "running",
                "lease_token": statement.excluded.lease_token,
                "lease_expires_at": statement.excluded.lease_expires_at,
                "execution_started_at": (
                    statement.excluded.execution_started_at
                ),
                "attempt_count": ExperimentResult.attempt_count + 1,
            },
            # Only an unfinished example whose lease is free or
            # expired. Otherwise nothing is updated and nothing is
            # returned.
            where=and_(
                ExperimentResult.status.notin_(TERMINAL_RESULT_STATUSES),
                or_(
                    ExperimentResult.lease_expires_at.is_(None),
                    ExperimentResult.lease_expires_at < func.now(),
                ),
            ),
        ).returning(
            ExperimentResult.id,
            ExperimentResult.attempt_count,
            ExperimentResult.model_completed_at,
            ExperimentResult.generated_output,
            ExperimentResult.retrieved_contexts,
        )

        row = self.db.execute(statement).first()
        self.db.commit()

        if row is None:
            return None

        return Lease(
            result_id=row.id,
            token=token,
            attempt_count=row.attempt_count,
            model_completed=row.model_completed_at is not None,
            generated_output=row.generated_output,
            retrieved_contexts=row.retrieved_contexts,
        )

    def _owned(self, lease: Lease):
        return and_(
            ExperimentResult.id == lease.result_id,
            ExperimentResult.lease_token == lease.token,
            ExperimentResult.status == "running",
        )

    def save_output(
        self,
        lease: Lease,
        *,
        output: str | None,
        latency_ms: int,
        input_tokens: int | None,
        output_tokens: int | None,
        estimated_cost: float | None,
        retrieved_contexts: list[dict[str, Any]] | None = None,
    ) -> None:
        """
        Checkpoint the model output (or the endpoint's answer and
        retrieved passages) before evaluation, so an evaluation
        failure or a crash never loses a paid-for response, and a
        resumed run evaluates exactly what was returned. Also
        renews the lease for the evaluation.
        """

        result = self.db.execute(
            update(ExperimentResult)
            .where(self._owned(lease))
            .values(
                generated_output=output,
                retrieved_contexts=retrieved_contexts,
                latency_ms=latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost=estimated_cost,
                model_completed_at=func.now(),
                lease_expires_at=func.now() + self.lease,
                error=None,
            )
        )

        if result.rowcount != 1:
            self.db.rollback()
            raise LeaseLostError("The example's lease was lost.")

        self.db.commit()

    def complete(
        self,
        lease: Lease,
        *,
        experiment_id: UUID,
        outcomes: list[dict[str, Any]],
        evaluation_status: str,
    ) -> None:
        """
        Persist the evaluation results, the terminal status and
        the progress counters in one transaction.
        """

        try:
            result = self.db.execute(
                update(ExperimentResult)
                .where(self._owned(lease))
                .values(
                    status="completed",
                    evaluation_status=evaluation_status,
                    lease_token=None,
                    lease_expires_at=None,
                )
            )

            if result.rowcount != 1:
                raise LeaseLostError("The example's lease was lost.")

            self.db.add_all(
                EvaluationResult(
                    experiment_result_id=lease.result_id,
                    evaluator_name=outcome["evaluator_name"],
                    score=outcome.get("score"),
                    passed=outcome.get("passed"),
                    explanation=outcome.get("explanation"),
                    details=outcome.get("details") or {},
                )
                for outcome in outcomes
            )

            self._count(experiment_id, succeeded=True)

            self.db.commit()

        except Exception:
            self.db.rollback()
            raise

    def fail(
        self,
        lease: Lease,
        *,
        experiment_id: UUID,
        error: str,
    ) -> None:
        """Record a terminal failure. Any saved output is kept."""

        try:
            result = self.db.execute(
                update(ExperimentResult)
                .where(self._owned(lease))
                .values(
                    status="failed",
                    error=error[:MAX_ERROR_LENGTH],
                    lease_token=None,
                    lease_expires_at=None,
                )
            )

            if result.rowcount != 1:
                raise LeaseLostError("The example's lease was lost.")

            self._count(experiment_id, succeeded=False)

            self.db.commit()

        except Exception:
            self.db.rollback()
            raise

    def _count(self, experiment_id: UUID, *, succeeded: bool) -> None:
        # Incremented in SQL, not on a loaded object: workers
        # sharing an experiment would otherwise overwrite each
        # other's counts.
        counter = (
            Experiment.successful_examples
            if succeeded
            else Experiment.failed_examples
        )

        self.db.execute(
            update(Experiment)
            .where(Experiment.id == experiment_id)
            .values(
                {
                    Experiment.processed_examples: (
                        Experiment.processed_examples + 1
                    ),
                    counter: counter + 1,
                }
            )
        )

    def finalize(self, experiment_id: UUID, task_id: str) -> FinalizeOutcome:
        """
        Set the experiment's final status from its results, once
        every example has a terminal result.

        The status reflects the results in the database, not the
        Celery task's return, and the counters are recomputed
        from them. Safe to call from several workers: the
        experiment row is locked, and an experiment that is no
        longer running is left as it is.
        """

        try:
            experiment = self.db.scalar(
                select(Experiment)
                .where(Experiment.id == experiment_id)
                .with_for_update()
            )

            if (
                experiment is None
                or experiment.celery_task_id != task_id
                or experiment.status != "running"
            ):
                status = experiment.status if experiment else None
                self.db.rollback()
                return FinalizeOutcome(status=status)

            counts = dict(
                self.db.execute(
                    select(
                        ExperimentResult.status,
                        func.count(ExperimentResult.id),
                    )
                    .where(ExperimentResult.experiment_id == experiment_id)
                    .group_by(ExperimentResult.status)
                ).all()
            )

            successful = counts.get("completed", 0)
            failed = counts.get("failed", 0)
            unfinished = experiment.total_examples - successful - failed

            if unfinished > 0:
                next_expiry = self.db.scalar(
                    select(func.min(ExperimentResult.lease_expires_at)).where(
                        ExperimentResult.experiment_id == experiment_id,
                        ExperimentResult.status.notin_(
                            TERMINAL_RESULT_STATUSES
                        ),
                    )
                )

                self.db.rollback()

                return FinalizeOutcome(
                    status=None,
                    unfinished_examples=unfinished,
                    retry_after_seconds=_seconds_until(next_expiry),
                )

            experiment.processed_examples = successful + failed
            experiment.successful_examples = successful
            experiment.failed_examples = failed
            experiment.status = final_status(
                successful=successful,
                failed=failed,
            )
            experiment.completed_at = datetime.now(timezone.utc)

            self.db.commit()

            return FinalizeOutcome(status=experiment.status)

        except Exception:
            self.db.rollback()
            raise


def _seconds_until(moment: datetime | None) -> float:
    if moment is None:
        return DEFAULT_RETRY_AFTER_SECONDS

    remaining = (moment - datetime.now(timezone.utc)).total_seconds()

    # A little past the expiry, so the lease is free when the
    # task runs again.
    return max(remaining, 0) + 5
