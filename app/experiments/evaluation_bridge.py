import asyncio
import json
from typing import Any

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine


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
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:

        evaluation_input = EvaluationInput(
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