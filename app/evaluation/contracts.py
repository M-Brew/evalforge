from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.passages import Passage


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: str
    output: str

    reference: str | None = None

    # Ground-truth supporting information (the example's
    # reference_context). It is never shown to the model, so it
    # says what is true, not what the model was given.
    context: str | None = None

    # The example's runtime input as an object: the values the
    # prompt template rendered, such as input.context. Evaluators
    # that need what the model was actually shown read it here.
    input_variables: dict[str, Any] = Field(
        default_factory=dict
    )

    # Passages the model was shown, when they come from somewhere
    # other than the example's input (such as a live retrieval
    # endpoint). None means: read them from input_variables.
    retrieved_contexts: list[Passage] | None = None

    # The example's reference_doc_ids as {id: grade}: which
    # passages are relevant, and how relevant (grade > 0). None
    # means the example is not labelled; an empty mapping means it
    # is labelled as having no relevant passages.
    relevant_doc_ids: dict[str, float] | None = None

    metadata: dict[str, Any] = Field(
        default_factory=dict
    )


NOT_APPLICABLE = "not_applicable"


class EvaluationOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluator_name: str

    score: float | None = None
    passed: bool | None = None

    explanation: str

    details: dict[str, Any] = Field(
        default_factory=dict
    )

    @classmethod
    def not_applicable(
        cls,
        evaluator_name: str,
        explanation: str,
        details: dict[str, Any] | None = None,
    ) -> "EvaluationOutcome":
        """
        An outcome for an example the metric does not apply to,
        such as retrieval recall for a question with no relevant
        passages. It has no score or verdict, and is neither a
        pass, a fail nor an evaluator error.
        """

        return cls(
            evaluator_name=evaluator_name,
            score=None,
            passed=None,
            explanation=explanation,
            details={**(details or {}), NOT_APPLICABLE: True},
        )

    @property
    def is_not_applicable(self) -> bool:
        return bool(self.details.get(NOT_APPLICABLE))
