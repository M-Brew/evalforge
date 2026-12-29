import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.abstention import AbstentionEvaluator
from app.evaluation.registry import EvaluatorRegistry


REFUSAL = "I cannot determine that from the information provided."


def data(output: str, metadata: dict) -> EvaluationInput:
    return EvaluationInput(input="q", output=output, metadata=metadata)


@pytest.mark.parametrize(
    ("output", "answerable", "outcome", "passed"),
    [
        ("It costs GHS 50.", True, "answered", True),
        (REFUSAL, False, "correct_abstention", True),
        ("Calls cost GHS 5 per minute.", False, "answered_unanswerable", False),
        (REFUSAL, True, "over_abstention", False),
    ],
)
def test_outcomes(output, answerable, outcome, passed):
    result = AbstentionEvaluator().evaluate(
        data(output, {"answerable": answerable})
    )

    assert result.details["outcome"] == outcome
    assert result.passed is passed
    assert result.score == (1.0 if passed else 0.0)


def test_matching_ignores_case_whitespace_and_curly_apostrophes():
    result = AbstentionEvaluator().evaluate(
        data("Sorry,  I DON\u2019T\nknow.", {"answerable": False})
    )

    assert result.details["abstained"] is True
    assert result.details["matched_phrase"] == "i don't know"


def test_missing_label_is_an_error():
    with pytest.raises(ValueError, match="metadata.answerable"):
        AbstentionEvaluator().evaluate(data(REFUSAL, {}))


def test_non_boolean_label_is_an_error():
    with pytest.raises(ValueError, match="true or false"):
        AbstentionEvaluator().evaluate(data(REFUSAL, {"answerable": "no"}))


@pytest.mark.asyncio
async def test_config_sets_phrases_and_label_field():
    registry = EvaluatorRegistry()
    registry.register(AbstentionEvaluator())
    engine = EvaluationEngine(registry)

    item = data("No idea, sorry.", {"in_context": False})

    [default] = await engine.run(
        item, ["abstention"], {"abstention": {"label_field": "in_context"}}
    )
    [custom] = await engine.run(
        item,
        ["abstention"],
        {"abstention": {"label_field": "in_context", "phrases": ["no idea"]}},
    )

    assert default.passed is False
    assert custom.passed is True


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [{"phrases": []}, {"phrases": ["  "]}, {"bogus": 1}])
async def test_invalid_config_is_rejected(config):
    registry = EvaluatorRegistry()
    registry.register(AbstentionEvaluator())
    engine = EvaluationEngine(registry)

    with pytest.raises(ValueError, match="Invalid config"):
        await engine.run(data(REFUSAL, {"answerable": False}), ["abstention"], {"abstention": config})
