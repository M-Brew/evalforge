import logging
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.adapters.base import ModelAdapter, ModelRequest, ModelResponse
from app.adapters.http_target import (
    HttpTargetAdapter,
    TargetAdapter,
    TargetRequest,
    TargetResponse,
)
from app.adapters.target_config import HttpTarget
from app.core.config import settings
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.execution_store import (
    ExecutionStore,
    Lease,
    LeaseLostError,
    PostgresExecutionStore,
)
from app.experiments.prompt_renderer import PromptRenderer
from app.observability.metrics import (
    EVALUATOR_FAILURES,
    EXAMPLE_RESULTS,
    EXPERIMENTS,
)
from app.observability.tracing import get_tracer
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    Experiment,
)


logger = logging.getLogger(__name__)

tracer = get_tracer(__name__)

# Experiment states a worker may act on.
EXECUTABLE_STATUSES = frozenset({"queued", "running"})

# Experiment states after which there is nothing left to do.
FINISHED_STATUSES = frozenset({"completed", "completed_with_errors", "failed"})


class ExperimentExecutionError(Exception):
    pass


class ExperimentClaimError(ExperimentExecutionError):
    """The task may not execute this experiment."""


class ExperimentAlreadyFinishedError(ExperimentClaimError):
    """
    The experiment finished, for example in another delivery of
    the same task. Nothing to do; not an error for the task.
    """


class PromptTooLargeError(ExperimentExecutionError):
    pass


class ExamplesStillLeasedError(ExperimentExecutionError):
    """
    Some examples are held by another worker (or by one that
    died and whose lease has not yet expired), so the experiment
    cannot be finalized yet. The task should run again after
    ``retry_after_seconds``.
    """

    def __init__(self, unfinished: int, retry_after_seconds: float):
        super().__init__(
            f"{unfinished} example(s) are still being executed."
        )
        self.unfinished = unfinished
        self.retry_after_seconds = retry_after_seconds


def is_evaluator_failure(outcome: dict[str, Any]) -> bool:
    details = outcome.get("details") or {}
    return bool(details.get("evaluation_failed"))


class ExperimentRunner:

    def __init__(
        self,
        *,
        db: Session,
        model_adapter: ModelAdapter,
        evaluation_bridge: ExperimentEvaluationBridge,
        prompt_renderer: PromptRenderer | None = None,
        store: ExecutionStore | None = None,
        max_example_attempts: int | None = None,
        max_prompt_characters: int | None = None,
        target_adapter: TargetAdapter | None = None,
    ):
        self.db = db
        self.model_adapter = model_adapter
        self.target_adapter = target_adapter or HttpTargetAdapter()
        self.evaluation_bridge = evaluation_bridge
        self.prompt_renderer = (
            prompt_renderer or PromptRenderer()
        )
        self.store = store or PostgresExecutionStore(
            db,
            lease_seconds=settings.example_lease_seconds,
        )
        self.max_example_attempts = (
            max_example_attempts or settings.max_example_attempts
        )
        self.max_prompt_characters = (
            max_prompt_characters or settings.max_prompt_characters
        )

    def run(
        self,
        experiment_id: UUID,
        task_id: str,
    ) -> dict[str, Any]:
        """
        Execute or resume an experiment owned by ``task_id``.

        Safe to run more than once, and concurrently, for the same
        task: each example is executed only by the worker holding
        its lease, finished examples are skipped, and an example
        whose model output was saved is evaluated again without
        calling the model.

        Raises ExamplesStillLeasedError if another worker still
        holds some examples. Unexpected errors (for example, a
        lost database connection) are raised without changing the
        experiment's status, so the caller can decide whether to
        retry or to mark it failed.
        """

        try:
            experiment, examples = self._claim(
                experiment_id,
                task_id,
            )

            evaluator_entries = (
                experiment.evaluator_config["evaluators"]
            )

            evaluator_names = [
                item["name"]
                for item in evaluator_entries
            ]

            evaluator_configs = {
                item["name"]: item.get("config") or {}
                for item in evaluator_entries
            }

            for example in examples:
                self._process(
                    experiment=experiment,
                    example=example,
                    evaluator_names=evaluator_names,
                    evaluator_configs=evaluator_configs,
                )

            outcome = self.store.finalize(experiment.id, task_id)

            if outcome.status is None:
                raise ExamplesStillLeasedError(
                    outcome.unfinished_examples,
                    outcome.retry_after_seconds,
                )

            self.db.refresh(experiment)

            if experiment.status in FINISHED_STATUSES:
                EXPERIMENTS.labels(status=experiment.status).inc()

            return {
                "experiment_id": str(experiment.id),
                "status": experiment.status,
                "total_examples": experiment.total_examples,
                "processed_examples": experiment.processed_examples,
                "successful_examples": experiment.successful_examples,
                "failed_examples": experiment.failed_examples,
            }

        except Exception:
            self.db.rollback()
            raise

    def _process(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]],
    ) -> None:
        """Execute one example if this worker can lease it."""

        lease = self.store.acquire(experiment.id, example.id)

        if lease is None:
            # Finished, or another worker is executing it.
            return

        log_extra = {
            "experiment_id": str(experiment.id),
            "dataset_example_id": str(example.id),
            "attempt": lease.attempt_count,
        }

        if lease.attempt_count > self.max_example_attempts:
            # Every earlier attempt ended with its worker dying
            # while holding the example. Stop, rather than risk
            # paying for the same failing call indefinitely.
            logger.error("Example exceeded its attempts", extra=log_extra)

            self._fail(
                experiment,
                lease,
                f"The example was started "
                f"{lease.attempt_count - 1} times without finishing "
                f"(the worker stopped each time). It was not "
                f"retried again.",
            )
            return

        if lease.attempt_count > 1:
            logger.warning(
                "Resuming an example a previous worker did not finish",
                extra={**log_extra, "output_saved": lease.model_completed},
            )

        try:
            self._execute_example(
                experiment=experiment,
                example=example,
                lease=lease,
                evaluator_names=evaluator_names,
                evaluator_configs=evaluator_configs,
            )

        except LeaseLostError:
            # Another worker took the example over after our
            # lease expired; its result stands.
            self.db.rollback()
            logger.warning("Example lease lost", extra=log_extra)

        except Exception as exc:
            self.db.rollback()
            self._fail(experiment, lease, str(exc) or type(exc).__name__)

    def _fail(
        self,
        experiment: Experiment,
        lease: Lease,
        error: str,
    ) -> None:
        try:
            self.store.fail(
                lease,
                experiment_id=experiment.id,
                error=error,
            )
            EXAMPLE_RESULTS.labels(status="failed").inc()

        except LeaseLostError:
            self.db.rollback()

    def _claim(
        self,
        experiment_id: UUID,
        task_id: str,
    ) -> tuple[Experiment, list[DatasetExample]]:
        """
        Lock the experiment and check that this task may run it.

        A task can start an experiment in ``queued`` state, or
        resume one in ``running`` state after redelivery. In
        both cases the experiment's stored Celery task ID must
        match: a different task can never take it over.
        """

        experiment = self.db.scalar(
            select(Experiment)
            .where(Experiment.id == experiment_id)
            .with_for_update()
        )

        if experiment is None:
            raise ExperimentClaimError("Experiment not found.")

        if experiment.celery_task_id != task_id:
            raise ExperimentClaimError(
                "Task does not own this experiment."
            )

        if experiment.status in FINISHED_STATUSES:
            raise ExperimentAlreadyFinishedError(
                f"Experiment cannot execute from status "
                f"'{experiment.status}'."
            )

        if experiment.status not in EXECUTABLE_STATUSES:
            raise ExperimentClaimError(
                f"Experiment cannot execute from status "
                f"'{experiment.status}'."
            )

        examples = self._load_examples(experiment)

        if experiment.status == "queued":
            experiment.status = "running"
            experiment.total_examples = len(examples)

            if experiment.started_at is None:
                experiment.started_at = datetime.now(timezone.utc)

        # Commits the transition and releases the row lock.
        self.db.commit()

        return experiment, examples

    def _load_examples(
        self,
        experiment: Experiment,
    ) -> list[DatasetExample]:

        dataset_version = self.db.scalar(
            select(DatasetVersion)
            .join(
                Dataset,
                DatasetVersion.dataset_id == Dataset.id,
            )
            .where(
                DatasetVersion.id == experiment.dataset_version_id,
                Dataset.project_id == experiment.project_id,
            )
        )

        if not dataset_version:
            raise ExperimentExecutionError(
                "Experiment dataset version is invalid."
            )

        examples = list(
            self.db.scalars(
                select(DatasetExample)
                .where(
                    DatasetExample.dataset_version_id
                    == dataset_version.id
                )
                .order_by(
                    DatasetExample.created_at,
                    DatasetExample.id,
                )
            ).all()
        )

        if not examples:
            raise ExperimentExecutionError(
                "The selected dataset version contains no examples."
            )

        return examples

    def _execute_example(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        lease: Lease,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]],
    ) -> None:
        """
        Execute one leased example and persist its terminal
        result.

        The sequence is: render the prompt, call the model, save
        the output and usage, run the evaluators, save their
        results and mark the example complete. For an endpoint
        target, the endpoint is called instead of rendering and
        calling a model, and its retrieved passages are saved with
        its answer. A lease whose output was saved by an earlier
        attempt skips straight to evaluation, so the model or
        endpoint is not called again.
        """

        with tracer.start_as_current_span(
            "example.process"
        ) as example_span:

            example_span.set_attribute(
                "experiment.id",
                str(experiment.id),
            )

            example_span.set_attribute(
                "dataset.example.id",
                str(example.id),
            )

            example_span.set_attribute(
                "example.resumed",
                lease.model_completed,
            )

            example_span.set_attribute(
                "example.attempt",
                lease.attempt_count,
            )

            if lease.model_completed:
                generated_output = lease.generated_output or ""
                retrieved_contexts = lease.retrieved_contexts

            elif experiment.target_type == "http":
                target_response = self._call_target(
                    experiment=experiment,
                    example=example,
                    lease=lease,
                )
                generated_output = target_response.answer or ""
                retrieved_contexts = target_response.contexts

                # Checkpoint, as for a model: a resumed task
                # evaluates the saved answer and passages without
                # calling the endpoint again.
                self.store.save_output(
                    lease,
                    output=target_response.answer,
                    latency_ms=target_response.latency_ms,
                    input_tokens=target_response.input_tokens,
                    output_tokens=target_response.output_tokens,
                    estimated_cost=target_response.estimated_cost,
                    retrieved_contexts=target_response.contexts,
                )

            else:
                response, latency_ms = self._generate(
                    experiment=experiment,
                    example=example,
                )
                generated_output = response.output
                retrieved_contexts = None

                # Checkpoint: if evaluation fails or the worker is
                # interrupted, the output is kept and a resumed
                # task evaluates it instead of paying for another
                # model call.
                self.store.save_output(
                    lease,
                    output=response.output,
                    latency_ms=latency_ms,
                    input_tokens=response.input_tokens,
                    output_tokens=response.output_tokens,
                    estimated_cost=response.estimated_cost,
                )

            # Evaluate the response. A failing evaluator is
            # recorded as its outcome, not raised; only a problem
            # with the evaluator configuration raises.
            with tracer.start_as_current_span("evaluation.run"):
                outcomes = self.evaluation_bridge.evaluate(
                    dataset_input=example.input,
                    generated_output=generated_output,
                    reference_answer=example.reference_answer,
                    reference_context=example.reference_context,
                    reference_doc_ids=example.reference_doc_ids,
                    metadata=example.metadata_,
                    retrieved_contexts=retrieved_contexts,
                    evaluator_names=evaluator_names,
                    evaluator_configs=evaluator_configs,
                )

            failed_evaluators = [
                outcome["evaluator_name"]
                for outcome in outcomes
                if is_evaluator_failure(outcome)
            ]

            for name in failed_evaluators:
                EVALUATOR_FAILURES.labels(evaluator=name).inc()

            # The model output is valid even if an evaluator
            # failed, so the example is completed, with the
            # evaluation marked as having errors.
            evaluation_status = (
                "completed_with_errors"
                if failed_evaluators
                else "completed"
            )

            example_span.set_attribute(
                "evaluation.status",
                evaluation_status,
            )

            self.store.complete(
                lease,
                experiment_id=experiment.id,
                outcomes=outcomes,
                evaluation_status=evaluation_status,
            )

            EXAMPLE_RESULTS.labels(status="completed").inc()

    def _call_target(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        lease: Lease,
    ) -> TargetResponse:
        """Send the example's input to the endpoint."""

        with tracer.start_as_current_span("target.execution"):
            return self.target_adapter.call(
                TargetRequest(
                    target=HttpTarget.model_validate(
                        experiment.target_config
                    ),
                    # Only the runtime input, as for prompts:
                    # references and metadata are never sent.
                    input=example.input,
                    example_id=example.external_id,
                    # The result row is the same for every attempt
                    # at the example.
                    idempotency_key=str(lease.result_id),
                )
            )

    def _generate(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
    ) -> tuple[ModelResponse, int]:
        """Render the prompt and call the model."""

        # 1. Render the prompt.
        #
        # Only the example's runtime input is exposed to the
        # prompt. reference_answer, reference_context and
        # metadata are for evaluation and are passed to the
        # evaluation bridge only.
        with tracer.start_as_current_span("prompt.render"):
            prompt = self.prompt_renderer.render(
                template=experiment.prompt_template,
                variables=example.input,
            )

        if len(prompt) > self.max_prompt_characters:
            raise PromptTooLargeError(
                f"The rendered prompt has {len(prompt)} characters; "
                f"the limit is {self.max_prompt_characters}."
            )

        request = ModelRequest(
            model_provider=experiment.model_provider,
            model_name=experiment.model_name,
            prompt=prompt,
            parameters=experiment.model_parameters,
        )

        # 2. Generate the model response.
        with tracer.start_as_current_span("model.execution"):
            start_time = time.perf_counter()

            response = self.model_adapter.generate(request)

            latency_ms = int(
                (time.perf_counter() - start_time) * 1000
            )

        return response, latency_ms


def mark_experiment_failed(
    db: Session,
    *,
    experiment_id: UUID,
    task_id: str,
) -> bool:
    """
    Mark an experiment failed after an unrecoverable task error.

    Only applies while the experiment is still queued or
    running and owned by ``task_id``, so a task that was
    rejected by the claim can never fail someone else's
    experiment. Returns whether the experiment was changed.
    """

    result = db.execute(
        update(Experiment)
        .where(
            Experiment.id == experiment_id,
            Experiment.celery_task_id == task_id,
            Experiment.status.in_(EXECUTABLE_STATUSES),
        )
        .values(
            status="failed",
            completed_at=datetime.now(timezone.utc),
        )
    )

    db.commit()

    return result.rowcount == 1
