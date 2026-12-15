import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.adapters.base import ModelAdapter, ModelRequest
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.prompt_renderer import PromptRenderer
from app.observability.tracing import get_tracer
from app.models.entities import (
    Dataset,
    DatasetExample,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentResult,
)


tracer = get_tracer(__name__)

# A result in one of these states is never executed again.
# Failed examples are terminal for this first implementation:
# retrying an unknown failure silently could repeat a
# permanent error (for example, a prompt-rendering error).
TERMINAL_RESULT_STATUSES = frozenset({"completed", "failed"})

# Experiment states a worker may act on.
EXECUTABLE_STATUSES = frozenset({"queued", "running"})


class ExperimentExecutionError(Exception):
    pass


class ExperimentClaimError(ExperimentExecutionError):
    """The task may not execute this experiment."""


class ExperimentRunner:

    def __init__(
        self,
        *,
        db: Session,
        model_adapter: ModelAdapter,
        evaluation_bridge: ExperimentEvaluationBridge,
        prompt_renderer: PromptRenderer | None = None,
    ):
        self.db = db
        self.model_adapter = model_adapter
        self.evaluation_bridge = evaluation_bridge
        self.prompt_renderer = (
            prompt_renderer or PromptRenderer()
        )

    def run(
        self,
        experiment_id: UUID,
        task_id: str,
    ) -> dict[str, Any]:
        """
        Execute or resume an experiment owned by ``task_id``.

        Safe to call again with the same task ID after an
        interruption: examples with a terminal result are
        skipped, and an example whose model output was saved
        but not yet evaluated reuses that output.

        Unexpected errors (for example, a lost database
        connection) are raised without changing the
        experiment's status, so the caller can decide whether
        to retry or to mark it failed.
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

            results_by_example = self._load_results(experiment)

            for example in examples:
                existing_result = results_by_example.get(example.id)

                if (
                    existing_result is not None
                    and existing_result.status
                    in TERMINAL_RESULT_STATUSES
                ):
                    continue

                try:
                    self._execute_example(
                        experiment=experiment,
                        example=example,
                        evaluator_names=evaluator_names,
                        evaluator_configs=evaluator_configs,
                        existing_result=existing_result,
                        results_by_example=results_by_example,
                    )

                except Exception as exc:
                    self.db.rollback()

                    self._persist_failed_result(
                        experiment=experiment,
                        example=example,
                        error=str(exc),
                        existing_result=results_by_example.get(
                            example.id
                        ),
                    )

            self._finalize(experiment)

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

    def _load_results(
        self,
        experiment: Experiment,
    ) -> dict[UUID, ExperimentResult]:
        """Results persisted by an earlier attempt of this task."""

        results = self.db.scalars(
            select(ExperimentResult).where(
                ExperimentResult.experiment_id == experiment.id
            )
        ).all()

        return {
            result.dataset_example_id: result
            for result in results
        }

    def _execute_example(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]],
        existing_result: ExperimentResult | None = None,
        results_by_example: dict[UUID, ExperimentResult] | None = None,
    ) -> None:
        """
        Execute one example and persist its terminal result.

        ``existing_result`` is a non-terminal result saved by an
        interrupted attempt: its model output is reused, so the
        model is not called again for that example.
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
                existing_result is not None,
            )

            if existing_result is not None:
                result = existing_result
                generated_output = result.generated_output

            else:
                result = self._generate(
                    experiment=experiment,
                    example=example,
                )
                generated_output = result.generated_output

                if results_by_example is not None:
                    results_by_example[example.id] = result

            # 3. Evaluate the response.
            with tracer.start_as_current_span("evaluation.run"):
                outcomes = self.evaluation_bridge.evaluate(
                    dataset_input=example.input,
                    generated_output=generated_output,
                    reference_answer=example.reference_answer,
                    reference_context=example.reference_context,
                    evaluator_names=evaluator_names,
                    evaluator_configs=evaluator_configs,
                )

            # 4. Persist the evaluation results, the terminal
            # result status and the progress counters in one
            # transaction.
            for outcome in outcomes:
                evaluation_result = EvaluationResult(
                    experiment_result_id=result.id,
                    evaluator_name=outcome["evaluator_name"],
                    score=outcome.get("score"),
                    passed=outcome.get("passed"),
                    explanation=outcome.get("explanation"),
                    details=outcome.get("details"),
                )

                self.db.add(evaluation_result)

            result.status = "completed"
            self._count_processed(experiment, succeeded=True)

            self.db.commit()

    def _generate(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
    ) -> ExperimentResult:
        """Render the prompt, call the model and save the output."""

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

        # The output is saved before evaluation, as a
        # checkpoint: if evaluation fails or the worker is
        # interrupted, a resumed task evaluates this output
        # instead of paying for another model call.
        result = ExperimentResult(
            experiment_id=experiment.id,
            dataset_example_id=example.id,
            generated_output=response.output,
            status="running",
            latency_ms=latency_ms,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            estimated_cost=response.estimated_cost,
            error=None,
        )

        self.db.add(result)
        self.db.commit()
        self.db.refresh(result)

        return result

    def _persist_failed_result(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        error: str,
        existing_result: ExperimentResult | None = None,
    ) -> None:

        if existing_result is not None:
            existing_result.status = "failed"
            existing_result.error = error[:4000]
        else:
            failed_result = ExperimentResult(
                experiment_id=experiment.id,
                dataset_example_id=example.id,
                generated_output=None,
                status="failed",
                latency_ms=None,
                input_tokens=None,
                output_tokens=None,
                estimated_cost=None,
                error=error[:4000],
            )

            self.db.add(failed_result)

        self._count_processed(experiment, succeeded=False)

        self.db.commit()

    @staticmethod
    def _count_processed(
        experiment: Experiment,
        *,
        succeeded: bool,
    ) -> None:
        """
        Advance the progress counters.

        Called just before the commit that persists the
        example's terminal result, so the counters and the
        results are always committed together.
        """

        experiment.processed_examples = (
            (experiment.processed_examples or 0) + 1
        )

        if succeeded:
            experiment.successful_examples = (
                (experiment.successful_examples or 0) + 1
            )
        else:
            experiment.failed_examples = (
                (experiment.failed_examples or 0) + 1
            )

    def _finalize(self, experiment: Experiment) -> None:

        if experiment.failed_examples == 0:
            experiment.status = "completed"
        elif experiment.successful_examples > 0:
            experiment.status = "completed_with_errors"
        else:
            experiment.status = "failed"

        experiment.completed_at = datetime.now(timezone.utc)

        self.db.commit()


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
