import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)
from app.evaluation.evaluators.token_metrics import (
    TokenF1Evaluator,
)
from app.evaluation.registry import EvaluatorRegistry


def make_engine() -> EvaluationEngine:
    registry = EvaluatorRegistry()
    registry.register(ExactMatchEvaluator())
    registry.register(TokenF1Evaluator())
    return EvaluationEngine(registry)


# Token F1 of this pair is 0.8: precision 4/6, recall 4/4.
DATA = EvaluationInput(
    input="Capital of Ghana?",
    output="The capital of Ghana is Accra",
    reference="capital of Ghana Accra",
)


def outcome_for(outcomes, name):
    return next(o for o in outcomes if o.evaluator_name == name)


@pytest.mark.asyncio
async def test_engine_applies_threshold_config():
    engine = make_engine()

    default = await engine.run(DATA, ["token_f1"])
    strict = await engine.run(
        DATA,
        ["token_f1"],
        {"token_f1": {"threshold": 0.9}},
    )

    assert outcome_for(default, "token_f1").passed is True
    assert outcome_for(strict, "token_f1").passed is False
    assert outcome_for(strict, "token_f1").details["threshold"] == 0.9


@pytest.mark.asyncio
async def test_config_does_not_change_registered_evaluator():
    engine = make_engine()

    await engine.run(
        DATA,
        ["token_f1"],
        {"token_f1": {"threshold": 0.9}},
    )
    after = await engine.run(DATA, ["token_f1"])

    assert outcome_for(after, "token_f1").details["threshold"] == 0.8


@pytest.mark.asyncio
async def test_exact_match_case_sensitive_config():
    engine = make_engine()
    data = EvaluationInput(input="q", output="Accra", reference="accra")

    default = await engine.run(data, ["exact_match"])
    sensitive = await engine.run(
        data,
        ["exact_match"],
        {"exact_match": {"case_sensitive": True}},
    )

    assert outcome_for(default, "exact_match").passed is True
    assert outcome_for(sensitive, "exact_match").passed is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name, config",
    [
        ("token_f1", {"treshold": 0.9}),
        ("token_f1", {"threshold": 1.5}),
        ("exact_match", {"threshold": 0.5}),
    ],
)
async def test_invalid_config_raises(name, config):
    engine = make_engine()

    with pytest.raises(ValueError, match=f"evaluator '{name}'"):
        await engine.run(DATA, [name], {name: config})
