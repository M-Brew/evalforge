from functools import lru_cache
from typing import TYPE_CHECKING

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

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=2)
def load_embedding_model(
    model_name: str,
) -> "SentenceTransformer":

    # Imported here, not at module level: it loads PyTorch, which
    # only workers that compute similarity need. The API builds
    # the evaluator registry to check datasets at experiment
    # creation and should not pay for it.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def cosine_similarity(
    vector_a,
    vector_b,
) -> float:

    dot_product = float(
        vector_a @ vector_b
    )

    norm_a = float(
        (vector_a @ vector_a) ** 0.5
    )

    norm_b = float(
        (vector_b @ vector_b) ** 0.5
    )

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot_product / (norm_a * norm_b)


class SemanticSimilarityEvaluator(BaseEvaluator):

    name = "semantic_similarity"

    category = "reference"
    description = (
        "The answer means the same as the reference answer "
        "(embedding similarity)."
    )
    requirements = ("reference_answer",)

    options_model = ThresholdOptions

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        threshold: float = 0.75,
    ):
        self.model_name = model_name

        self.threshold = ThresholdConfig(
            minimum_score=threshold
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
                "Semantic similarity requires a reference answer."
            )

        model = load_embedding_model(
            self.model_name
        )

        embeddings = model.encode(
            [
                data.output,
                data.reference,
            ],
            normalize_embeddings=True,
        )

        similarity = cosine_similarity(
            embeddings[0],
            embeddings[1],
        )

        passed = (
            similarity >= self.threshold.minimum_score
        )

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=similarity,
            passed=passed,
            explanation=(
                f"Semantic similarity: {similarity:.4f}. "
                f"Required: "
                f"{self.threshold.minimum_score:.4f}."
            ),
            details={
                "model_name": self.model_name,
                "threshold": self.threshold.minimum_score,
            },
        )