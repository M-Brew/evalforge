import copy
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)


class EvaluatorOptions(BaseModel):
    """
    Per-experiment options an evaluator accepts.

    The base model accepts no options; evaluators that can be
    configured declare a subclass with their own fields.
    """

    model_config = ConfigDict(extra="forbid")


class ThresholdOptions(EvaluatorOptions):
    threshold: float = Field(ge=0.0, le=1.0)


class BaseEvaluator:

    name: str

    options_model: type[EvaluatorOptions] = EvaluatorOptions

    def configure(
        self,
        config: dict[str, Any] | None,
    ) -> "BaseEvaluator":
        """
        Return an evaluator with the given options applied.

        The registered evaluator is shared, so options are applied
        to a copy. An empty config returns the evaluator unchanged.
        """

        if not config:
            return self

        try:
            options = self.options_model.model_validate(config)
        except ValidationError as exc:
            raise ValueError(
                f"Invalid config for evaluator '{self.name}': {exc}"
            ) from exc

        overrides = options.model_dump(exclude_unset=True)

        if not overrides:
            return self

        configured = copy.copy(self)
        configured.apply_options(overrides)

        return configured

    def apply_options(
        self,
        overrides: dict[str, Any],
    ) -> None:
        for key, value in overrides.items():
            setattr(self, key, value)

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
