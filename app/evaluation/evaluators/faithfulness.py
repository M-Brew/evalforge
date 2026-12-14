import json
from typing import Any

from litellm import acompletion

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    ThresholdOptions,
)


class FaithfulnessEvaluator(BaseEvaluator):

    name = "faithfulness"

    options_model = ThresholdOptions

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        threshold: float = 0.8,
    ):
        self.model = model
        self.api_key = api_key
        self.threshold = threshold

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        if not data.context:
            raise ValueError(
                "Faithfulness evaluation requires context."
            )

        prompt = f"""
            You are evaluating the faithfulness of an AI-generated
            answer against supplied context.

            Context:
            {data.context}

            Question:
            {data.input}

            Generated answer:
            {data.output}

            Identify whether the answer contains claims that are
            unsupported by the supplied context.

            Return only valid JSON:
            {{
              "score": 0.0,
              "passed": false,
              "explanation": "Your explanation",
              "supported_claims": [],
              "unsupported_claims": []
            }}

            Scoring:
            - 1.0 means all substantive claims are supported.
            - 0.0 means none of the substantive claims are supported.
            - Intermediate scores represent the proportion of
              substantive claims that are supported.

            Do not use outside knowledge to justify a claim.
            Evaluate only against the supplied context.
            """

        response = await acompletion(
            model=self.model,
            api_key=self.api_key,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            response_format={
                "type": "json_object",
            },
            temperature=0,
        )

        content = response.choices[0].message.content

        if not content:
            raise ValueError(
                "The faithfulness judge returned an empty response."
            )

        try:
            result: dict[str, Any] = json.loads(content)

        except json.JSONDecodeError as exc:
            raise ValueError(
                "The faithfulness judge returned invalid JSON."
            ) from exc

        score = float(result["score"])

        if not 0.0 <= score <= 1.0:
            raise ValueError(
                "Faithfulness score must be between 0 and 1."
            )

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=str(result["explanation"]),
            details={
                "model": self.model,
                "threshold": self.threshold,
                "supported_claims": result.get(
                    "supported_claims", []
                ),
                "unsupported_claims": result.get(
                    "unsupported_claims", []
                ),
            },
        )