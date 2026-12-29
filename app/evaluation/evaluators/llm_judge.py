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


class LLMJudgeEvaluator(BaseEvaluator):

    name = "llm_judge"

    category = "generation"
    description = (
        "A judge model rates the answer's relevance, correctness "
        "and completeness."
    )
    needs_judge = True

    options_model = ThresholdOptions

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        threshold: float = 0.7,
    ):
        self.model = model
        self.api_key = api_key
        self.threshold = threshold

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        prompt = f"""
            You are an impartial evaluator of AI-generated responses.

            Evaluate the generated response against the user's question.

            Question:
            {data.input}

            Reference answer:
            {data.reference or "Not provided"}

            Generated answer:
            {data.output}

            Evaluate:
            1. Relevance
            2. Correctness
            3. Completeness

            Return only valid JSON with this structure:
            {{
              "score": 0.0,
              "passed": false,
              "explanation": "Your explanation",
              "dimensions": {{
                "relevance": 0.0,
                "correctness": 0.0,
                "completeness": 0.0
              }}
            }}

            All scores must be between 0 and 1.
            A passing result requires an overall score of at least
            {self.threshold}.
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
                "The judge returned an empty response."
            )

        try:
            result: dict[str, Any] = json.loads(content)

        except json.JSONDecodeError as exc:
            raise ValueError(
                "The judge returned invalid JSON."
            ) from exc

        score = float(result["score"])

        if not 0.0 <= score <= 1.0:
            raise ValueError(
                "Judge score must be between 0 and 1."
            )

        dimensions = result.get("dimensions", {})

        for dimension, value in dimensions.items():
            if not isinstance(value, (int, float)):
                raise ValueError(
                    f"Invalid score for dimension: {dimension}"
                )

            if not 0.0 <= value <= 1.0:
                raise ValueError(
                    f"Score for {dimension} must be between 0 and 1."
                )

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=str(result["explanation"]),
            details={
                "model": self.model,
                "threshold": self.threshold,
                "dimensions": dimensions,
            },
        )