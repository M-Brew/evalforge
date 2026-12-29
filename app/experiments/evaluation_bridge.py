import asyncio
import json
from typing import Any

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.passages import Passage, relevance_grades


def build_evaluation_input(
    *,
    dataset_input: dict[str, Any],
    generated_output: str,
    reference_answer: str | None,
    reference_context: str | None,
    reference_doc_ids: list[str] | dict[str, float] | None = None,
    metadata: dict[str, Any] | None = None,
    retrieved_contexts: list[dict[str, Any]] | None = None,
) -> EvaluationInput:
    """
    Map a dataset example and the model's output onto the
    evaluators' input. Also used to check examples when an
    experiment is created, so both see the same fields.

    retrieved_contexts are the passages an endpoint target
    returned, as saved on the result; None for model targets,
    whose passages are read from the example's input.
    """

    return EvaluationInput(
        # JSON rather than str(), which would give evaluators
        # such as the LLM judge a Python dict representation.
        input=json.dumps(
            dataset_input,
            ensure_ascii=False,
            default=str,
        ),
        output=generated_output,
        reference=reference_answer,
        context=reference_context,
        input_variables=dataset_input,
        relevant_doc_ids=relevance_grades(reference_doc_ids),
        metadata=metadata or {},
        retrieved_contexts=(
            None
            if retrieved_contexts is None
            else [
                Passage.model_validate(passage)
                for passage in retrieved_contexts
            ]
        ),
    )


class ExperimentEvaluationBridge:

    def __init__(self, engine: EvaluationEngine):
        self.engine = engine

    def evaluate(
        self,
        *,
        dataset_input: dict[str, Any],
        generated_output: str,
        reference_answer: str | None,
        reference_context: str | None,
        reference_doc_ids: list[str] | dict[str, float] | None = None,
        metadata: dict[str, Any] | None = None,
        retrieved_contexts: list[dict[str, Any]] | None = None,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:

        evaluation_input = build_evaluation_input(
            dataset_input=dataset_input,
            generated_output=generated_output,
            reference_answer=reference_answer,
            reference_context=reference_context,
            reference_doc_ids=reference_doc_ids,
            metadata=metadata,
            retrieved_contexts=retrieved_contexts,
        )

        # The runner is synchronous and runs in FastAPI's worker
        # thread pool, where no event loop is running.
        outcomes = asyncio.run(
            self.engine.run(
                evaluation_input,
                evaluator_names,
                evaluator_configs,
            )
        )

        return [
            self._normalise_outcome(outcome)
            for outcome in outcomes
        ]

    @staticmethod
    def _normalise_outcome(outcome: Any) -> dict[str, Any]:
        return {
            "evaluator_name": getattr(
                outcome,
                "evaluator_name",
                getattr(outcome, "name", "unknown"),
            ),
            "score": getattr(outcome, "score", None),
            "passed": getattr(outcome, "passed", None),
            "explanation": getattr(
                outcome,
                "explanation",
                None,
            ),
            "details": getattr(
                outcome,
                "details",
                None,
            ),
        }