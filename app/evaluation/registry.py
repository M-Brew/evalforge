from app.evaluation.evaluators.base import BaseEvaluator


class EvaluatorRegistry:

    def __init__(self):
        self._evaluators: dict[str, BaseEvaluator] = {}

    def register(
        self,
        evaluator: BaseEvaluator,
    ) -> None:

        if not evaluator.name:
            raise ValueError(
                "Evaluator must have a name."
            )

        if evaluator.name in self._evaluators:
            raise ValueError(
                f"Evaluator already registered: {evaluator.name}"
            )

        self._evaluators[evaluator.name] = evaluator

    def get(
        self,
        name: str,
    ) -> BaseEvaluator:

        try:
            return self._evaluators[name]

        except KeyError as exc:
            raise ValueError(
                f"Unknown evaluator: {name}"
            ) from exc

    def get_many(
        self,
        names: list[str],
    ) -> list[BaseEvaluator]:

        if len(names) != len(set(names)):
            raise ValueError(
                "Duplicate evaluator names are not allowed."
            )

        return [
            self.get(name)
            for name in names
        ]

    def list_names(self) -> list[str]:
        return sorted(self._evaluators.keys())