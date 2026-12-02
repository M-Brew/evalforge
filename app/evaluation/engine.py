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
    ) -> list[EvaluationOutcome]:

        evaluators = self.registry.get_many(
            evaluator_names
        )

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
                    details={
                        "error": str(exc),
                    },
                )

            outcomes.append(outcome)

        return outcomes