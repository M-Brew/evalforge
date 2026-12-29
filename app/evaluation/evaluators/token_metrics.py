import re
from collections import Counter

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    ThresholdOptions,
)
from app.evaluation.evaluators.thresholds import (
    ThresholdConfig,
)


def tokenize(text: str) -> list[str]:
    """
    Convert text into lowercase alphanumeric tokens.
    """

    return re.findall(
        r"\b\w+\b",
        text.casefold(),
        flags=re.UNICODE,
    )


def calculate_token_metrics(
    generated: str,
    reference: str,
) -> dict[str, float | int]:

    generated_tokens = tokenize(generated)
    reference_tokens = tokenize(reference)

    generated_counts = Counter(generated_tokens)
    reference_counts = Counter(reference_tokens)

    overlap = generated_counts & reference_counts

    true_positives = sum(overlap.values())

    false_positives = (
        len(generated_tokens) - true_positives
    )

    false_negatives = (
        len(reference_tokens) - true_positives
    )

    precision = (
        true_positives / len(generated_tokens)
        if generated_tokens
        else 0.0
    )

    recall = (
        true_positives / len(reference_tokens)
        if reference_tokens
        else 0.0
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )

    return {
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


class TokenF1Evaluator(BaseEvaluator):

    name = "token_f1"

    category = "reference"
    description = (
        "Word overlap between the answer and the reference answer "
        "(F1)."
    )
    requirements = ("reference_answer",)

    options_model = ThresholdOptions

    def __init__(
        self,
        threshold: ThresholdConfig | None = None,
    ):
        self.threshold = threshold or ThresholdConfig(
            minimum_score=0.8
        )

    def apply_options(
        self,
        overrides: dict,
    ) -> None:
        self.threshold = ThresholdConfig(
            minimum_score=overrides["threshold"]
        )

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        if data.reference is None:
            raise ValueError(
                "Token F1 requires a reference answer."
            )

        metrics = calculate_token_metrics(
            generated=data.output,
            reference=data.reference,
        )

        score = float(metrics["f1"])

        passed = (
            score >= self.threshold.minimum_score
        )

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=passed,
            explanation=(
                f"Token F1 score: {score:.4f}. "
                f"Required: {self.threshold.minimum_score:.4f}."
            ),
            details={
                **metrics,
                "threshold": self.threshold.minimum_score,
            },
        )