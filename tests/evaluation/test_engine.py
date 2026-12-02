import pytest

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.base import BaseEvaluator
from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)
from app.evaluation.registry import EvaluatorRegistry


class FailingEvaluator(BaseEvaluator):

    name = "failing"

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        raise RuntimeError("Simulated failure")


class AsyncTestEvaluator(BaseEvaluator):

    name = "async_test"

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=1.0,
            passed=True,
            explanation="Async evaluation succeeded.",
        )


@pytest.mark.asyncio
async def test_engine_runs_multiple_evaluators():

    registry = EvaluatorRegistry()

    registry.register(
        ExactMatchEvaluator()
    )

    registry.register(
        AsyncTestEvaluator()
    )

    engine = EvaluationEngine(registry)

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
        reference="Accra",
    )

    outcomes = await engine.run(
        data=data,
        evaluator_names=[
            "exact_match",
            "async_test",
        ],
    )

    assert len(outcomes) == 2
    assert all(
        outcome.passed is True
        for outcome in outcomes
    )


@pytest.mark.asyncio
async def test_engine_isolates_evaluator_failure():

    registry = EvaluatorRegistry()

    registry.register(
        FailingEvaluator()
    )

    registry.register(
        ExactMatchEvaluator()
    )

    engine = EvaluationEngine(registry)

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
        reference="Accra",
    )

    outcomes = await engine.run(
        data=data,
        evaluator_names=[
            "failing",
            "exact_match",
        ],
    )

    assert len(outcomes) == 2

    assert outcomes[0].score is None
    assert outcomes[0].passed is None
    assert "error" in outcomes[0].details

    assert outcomes[1].passed is True