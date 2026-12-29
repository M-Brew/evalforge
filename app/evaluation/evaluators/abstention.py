import re

from pydantic import Field, field_validator

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    EvaluatorOptions,
)


# Common ways a model says it cannot answer. For reliable results,
# set `phrases` to the exact wording the prompt template asks for.
DEFAULT_ABSTENTION_PHRASES = (
    "cannot determine",
    "can't determine",
    "unable to determine",
    "cannot answer",
    "can't answer",
    "unable to answer",
    "i don't know",
    "i do not know",
    "not enough information",
    "insufficient information",
    "information provided does not",
    "not mentioned in the context",
    "not provided in the context",
)


def normalise(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", text).strip().casefold()


class AbstentionOptions(EvaluatorOptions):
    phrases: list[str] = Field(
        default=list(DEFAULT_ABSTENTION_PHRASES),
        min_length=1,
    )

    # The metadata key holding the example's label.
    label_field: str = Field(default="answerable", min_length=1)

    @field_validator("phrases")
    @classmethod
    def phrases_not_blank(cls, phrases: list[str]) -> list[str]:
        if any(not phrase.strip() for phrase in phrases):
            raise ValueError("Abstention phrases cannot be blank.")

        return phrases


class AbstentionEvaluator(BaseEvaluator):
    """
    Check that the model declines when, and only when, the
    context cannot answer the question.

    Each example is labelled in metadata, as answerable (true or
    false). An answer counts as an abstention if it contains one
    of the configured phrases. There are four outcomes:

    - answered: answerable, and the model answered (pass)
    - correct_abstention: unanswerable, and the model declined
      (pass)
    - answered_unanswerable: unanswerable, but the model answered
      anyway. Whatever it said is not grounded in the context, so
      this is the hallucination case. (fail)
    - over_abstention: answerable, but the model declined (fail)
    """

    name = "abstention"

    category = "generation"
    description = (
        "The model declines when, and only when, the question "
        "cannot be answered from the context."
    )
    requirements = ("metadata.answerable",)

    options_model = AbstentionOptions

    def __init__(
        self,
        phrases: list[str] | tuple[str, ...] = DEFAULT_ABSTENTION_PHRASES,
        label_field: str = "answerable",
    ):
        self.phrases = list(phrases)
        self.label_field = label_field

    def _answerable(self, data: EvaluationInput) -> bool:
        if self.label_field not in data.metadata:
            raise ValueError(
                f"Abstention requires metadata.{self.label_field} "
                f"(true or false) on every example."
            )

        label = data.metadata[self.label_field]

        if not isinstance(label, bool):
            raise ValueError(
                f"metadata.{self.label_field} must be true or "
                f"false, not {label!r}."
            )

        return label

    def check_example(self, data: EvaluationInput) -> None:
        self._answerable(data)

    def _matched_phrase(self, output: str) -> str | None:
        text = normalise(output)

        for phrase in self.phrases:
            if normalise(phrase) in text:
                return phrase

        return None

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        answerable = self._answerable(data)
        matched_phrase = self._matched_phrase(data.output)
        abstained = matched_phrase is not None

        if answerable and not abstained:
            outcome = "answered"
            explanation = "The question was answerable and the model answered."

        elif not answerable and abstained:
            outcome = "correct_abstention"
            explanation = (
                "The context does not answer the question and "
                "the model declined."
            )

        elif not answerable:
            outcome = "answered_unanswerable"
            explanation = (
                "The context does not answer the question, but "
                "the model answered anyway: the answer is not "
                "grounded in the context."
            )

        else:
            outcome = "over_abstention"
            explanation = (
                "The question was answerable, but the model "
                "declined."
            )

        passed = abstained != answerable

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=1.0 if passed else 0.0,
            passed=passed,
            explanation=explanation,
            details={
                "outcome": outcome,
                "answerable": answerable,
                "abstained": abstained,
                "matched_phrase": matched_phrase,
            },
        )
