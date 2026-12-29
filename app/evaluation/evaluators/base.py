import copy
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.thresholds import ThresholdConfig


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

    # Whether the evaluator looks at the generated answer. Those
    # that do not (retrieval metrics) are the only ones an
    # endpoint experiment in retrieval mode, which produces no
    # answer, can use.
    needs_output: bool = True

    # How clients describe and group the evaluator (GET
    # /evaluators). category is "reference" (compares the answer
    # with the reference answer), "generation" (judges the answer
    # itself) or "retrieval" (judges the retrieved passages).
    category: str = "reference"
    description: str = ""

    # Dataset fields every example needs, as shown to users.
    requirements: tuple[str, ...] = ()

    # Calls the judge model (JUDGE_MODEL).
    needs_judge: bool = False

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

    def option_defaults(self) -> dict[str, Any]:
        """
        The value each option has when an experiment does not set
        it: this evaluator's current setting.
        """

        defaults = {}

        for name in self.options_model.model_fields:
            value = getattr(self, name, None)

            # Thresholds are kept as ThresholdConfig but set as a
            # plain number.
            if isinstance(value, ThresholdConfig):
                value = value.minimum_score

            if isinstance(value, (list, tuple)):
                value = list(value)

            defaults[name] = value

        return defaults

    def apply_options(
        self,
        overrides: dict[str, Any],
    ) -> None:
        for key, value in overrides.items():
            setattr(self, key, value)

    def check_example(
        self,
        data: EvaluationInput,
    ) -> None:
        """
        Raise ValueError if this example can never be evaluated,
        whatever the model answers: for example, a label the
        evaluator needs is missing. Called on every example when
        an experiment is created, with an empty output, so a
        dataset that does not suit the evaluator is rejected then
        rather than failing every example during the run.

        Only check the dataset: no model calls.
        """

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
