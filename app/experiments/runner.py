import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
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

class ExperimentExecutionError(Exception):
    pass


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

    def run(self, experiment_id: UUID) -> dict[str, Any]:

        experiment = self.db.scalar(
            select(Experiment)
            .where(Experiment.id == experiment_id)
            .with_for_update()
        )

        if not experiment:
            raise ExperimentExecutionError(
                "Experiment not found."
            )

        if experiment.status != "pending":
            raise ExperimentExecutionError(
                f"Cannot run an experiment with status "
                f"'{experiment.status}'."
            )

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
                .order_by(DatasetExample.created_at)
            ).all()
        )

        if not examples:
            raise ExperimentExecutionError(
                "The selected dataset version contains no examples."
            )

        experiment.status = "running"
        experiment.started_at = datetime.now(timezone.utc)

        self.db.commit()

        completed = 0
        failed = 0

        evaluator_entries = experiment.evaluator_config["evaluators"]

        evaluator_names = [
            item["name"]
            for item in evaluator_entries
        ]

        evaluator_configs = {
            item["name"]: item.get("config") or {}
            for item in evaluator_entries
        }

        try:
            for example in examples:
                try:
                    self._execute_example(
                        experiment=experiment,
                        example=example,
                        evaluator_names=evaluator_names,
                        evaluator_configs=evaluator_configs,
                    )
                    completed += 1

                except Exception as exc:
                    self.db.rollback()

                    self._persist_failed_result(
                        experiment=experiment,
                        example=example,
                        error=str(exc),
                    )

                    failed += 1

            if failed:
                experiment.status = "completed_with_errors"
            else:
                experiment.status = "completed"

            experiment.completed_at = datetime.now(timezone.utc)

            self.db.commit()

            return {
                "experiment_id": str(experiment.id),
                "status": experiment.status,
                "total_examples": len(examples),
                "completed_examples": completed,
                "failed_examples": failed,
            }

        except Exception:
            self.db.rollback()

            experiment = self.db.get(
                Experiment,
                experiment_id,
            )

            if experiment:
                experiment.status = "failed"
                experiment.completed_at = (
                    datetime.now(timezone.utc)
                )
                self.db.commit()

            raise

    def _execute_example(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]],
    ) -> None:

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

            # The result is saved before evaluation so that the
            # generated output is kept if evaluation fails.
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

            # 3. Evaluate the response.
            with tracer.start_as_current_span("evaluation.run"):
                outcomes = self.evaluation_bridge.evaluate(
                    dataset_input=example.input,
                    generated_output=response.output,
                    reference_answer=example.reference_answer,
                    reference_context=example.reference_context,
                    evaluator_names=evaluator_names,
                    evaluator_configs=evaluator_configs,
                )

            # 4. Persist the evaluation results.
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
            self.db.commit()

    def _persist_failed_result(
        self,
        *,
        experiment: Experiment,
        example: DatasetExample,
        error: str,
    ) -> None:

        existing_result = self.db.scalar(
            select(ExperimentResult).where(
                ExperimentResult.experiment_id == experiment.id,
                ExperimentResult.dataset_example_id == example.id,
            )
        )

        if existing_result:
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

        self.db.commit()