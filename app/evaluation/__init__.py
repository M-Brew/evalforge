from app.evaluation.engine import EvaluationEngine
from app.evaluation.registry import EvaluatorRegistry

from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)

from app.evaluation.evaluators.token_metrics import (
    TokenF1Evaluator,
)

from app.evaluation.evaluators.semantic_similarity import (
    SemanticSimilarityEvaluator,
)

from app.evaluation.evaluators.llm_judge import (
    LLMJudgeEvaluator,
)

from app.evaluation.evaluators.abstention import (
    AbstentionEvaluator,
)

from app.evaluation.evaluators.retrieval import (
    RETRIEVAL_EVALUATORS,
)

from app.evaluation.evaluators.context_judges import (
    ContextPrecisionEvaluator,
    ContextRecallEvaluator,
)

from app.evaluation.evaluators.faithfulness import (
    FaithfulnessEvaluator,
)


def create_evaluation_engine(
    judge_model: str | None = None,
    judge_api_key: str | None = None,
) -> EvaluationEngine:

    registry = EvaluatorRegistry()

    registry.register(
        ExactMatchEvaluator()
    )

    registry.register(
        TokenF1Evaluator()
    )

    registry.register(
        SemanticSimilarityEvaluator()
    )

    registry.register(
        AbstentionEvaluator()
    )

    for retrieval_evaluator in RETRIEVAL_EVALUATORS:
        registry.register(
            retrieval_evaluator()
        )

    if judge_model:
        registry.register(
            LLMJudgeEvaluator(
                model=judge_model,
                api_key=judge_api_key,
            )
        )

        registry.register(
            FaithfulnessEvaluator(
                model=judge_model,
                api_key=judge_api_key,
            )
        )

        registry.register(
            ContextPrecisionEvaluator(
                model=judge_model,
                api_key=judge_api_key,
            )
        )

        registry.register(
            ContextRecallEvaluator(
                model=judge_model,
                api_key=judge_api_key,
            )
        )

    return EvaluationEngine(registry)