from typing import Any

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.registry import EvaluatorRegistry


class EvaluationEngine:

    def __init__(
        self,
        registry: EvaluatorRegistry,
    ):
        self.registry = registry

    async def run(
        self,
        data: EvaluationInput,
        evaluator_names: list[str],
        evaluator_configs: dict[str, dict[str, Any]] | None = None,
    ) -> list[EvaluationOutcome]:

        evaluator_configs = evaluator_configs or {}

        # Configuration errors are raised rather than recorded as
        # an evaluator failure: they would affect every example.
        evaluators = [
            evaluator.configure(
                evaluator_configs.get(evaluator.name)
            )
            for evaluator in self.registry.get_many(
                evaluator_names
            )
        ]

        outcomes: list[EvaluationOutcome] = []

        for evaluator in evaluators:

            try:
                outcome = await evaluator.aevaluate(data)

            except Exception as exc:
                # An evaluator failure should not prevent
                # other evaluators from running.
                outcome = EvaluationOutcome(
                    evaluator_name=evaluator.name,
                    score=None,
                    passed=None,
                    explanation=(
                        f"Evaluation failed: {type(exc).__name__}"
                    ),
                    # evaluation_failed distinguishes an evaluator
                    # error from a low score; the experiment
                    # runner counts it and keeps the example's
                    # model output.
                    details={
                        "error": str(exc),
                        "error_type": type(exc).__name__,
                        "evaluation_failed": True,
                    },
                )

            outcomes.append(outcome)

        return outcomes