from typing import Any

from pydantic import Field

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    EvaluatorOptions,
)
from app.evaluation.judge import (
    judge_json,
    request_without_context,
)
from app.evaluation.passages import (
    format_context,
    format_passages,
)


class FaithfulnessOptions(EvaluatorOptions):
    threshold: float = Field(default=0.8, ge=0.0, le=1.0)

    # The key of the example's input that holds the context the
    # model was shown, i.e. the variable the prompt template
    # renders.
    context_field: str = Field(default="context", min_length=1)


class FaithfulnessEvaluator(BaseEvaluator):
    """
    Detect hallucination: claims in the answer that the context
    the model was shown does not support.

    The answer is checked against the example's input context
    (what the prompt gave the model), not against
    reference_context. An answer can only be unfaithful to what it
    was given: checking it against the ground truth instead would
    flag correct use of a passage the reference leaves out, and
    would pass claims taken from the reference that the model
    never saw. Whether the answer is right is measured by the
    reference-answer evaluators.
    """

    name = "faithfulness"

    category = "generation"
    description = (
        "Every claim in the answer is supported by the passages "
        "the model was given (detects hallucination)."
    )
    requirements = ("passages",)
    needs_judge = True

    options_model = FaithfulnessOptions

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        threshold: float = 0.8,
        context_field: str = "context",
    ):
        self.model = model
        self.api_key = api_key
        self.threshold = threshold
        self.context_field = context_field

    def _context(self, data: EvaluationInput) -> str:
        if data.retrieved_contexts is not None:
            return (
                format_passages(data.retrieved_contexts)
                or "(No passages were retrieved.)"
            )

        value = data.input_variables.get(self.context_field)

        if value is None or value == "" or value == []:
            raise ValueError(
                f"Faithfulness requires input.{self.context_field}: "
                f"the context the model was shown. Set the "
                f"evaluator's context_field if the prompt template "
                f"uses a different variable."
            )

        return format_context(value)

    def check_example(self, data: EvaluationInput) -> None:
        self._context(data)

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        context = self._context(data)

        prompt = f"""
            You are evaluating the faithfulness of an AI-generated
            answer against the context the AI was given.

            Context:
            {context}

            Request:
            {request_without_context(data, self.context_field)}

            Generated answer:
            {data.output}

            Break the answer into its substantive factual claims.
            For each claim, decide whether the context supports
            it. A claim is supported only if the context states it
            or it follows directly from the context (for example,
            arithmetic on figures in the context).

            An answer that declines to answer, or says the
            information is not available, makes no substantive
            claims.

            Return only valid JSON:
            {{
              "explanation": "Your explanation",
              "supported_claims": ["claim", "..."],
              "unsupported_claims": ["claim", "..."]
            }}

            Do not use outside knowledge to justify a claim.
            Evaluate only against the supplied context.
            """

        result = await judge_json(
            model=self.model,
            api_key=self.api_key,
            prompt=prompt,
            judge_name=self.name,
        )

        supported = claim_list(result, "supported_claims")
        unsupported = claim_list(result, "unsupported_claims")

        total = len(supported) + len(unsupported)

        # The score is computed from the claim verdicts rather than
        # asked of the judge, which keeps it consistent with the
        # claims shown. An answer with no claims (such as a
        # refusal) cannot be unfaithful.
        score = len(supported) / total if total else 1.0

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=str(result.get("explanation", "")),
            details={
                "model": self.model,
                "threshold": self.threshold,
                "context_field": self.context_field,
                "claim_count": total,
                "supported_claims": supported,
                "unsupported_claims": unsupported,
            },
        )


def claim_list(result: dict[str, Any], key: str) -> list[str]:
    claims = result.get(key, [])

    if not isinstance(claims, list):
        raise ValueError(
            f"The faithfulness judge returned {key} that is "
            f"not a list."
        )

    return [str(claim) for claim in claims if str(claim).strip()]
