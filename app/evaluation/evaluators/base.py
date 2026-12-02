from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)


class BaseEvaluator:

    name: str

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:
        raise NotImplementedError(
            f"{self.name} does not implement evaluate()."
        )

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:
        """
        Default asynchronous adapter for synchronous evaluators.

        Network-backed evaluators can override this method.
        """

        return self.evaluate(data)