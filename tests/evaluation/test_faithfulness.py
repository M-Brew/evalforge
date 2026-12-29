import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.faithfulness import FaithfulnessEvaluator
from app.evaluation.passages import format_context
from app.evaluation.registry import EvaluatorRegistry


SHOWN_CONTEXT = "The 10GB bundle costs GHS 90 and is valid for 30 days."
REFERENCE_CONTEXT = "REFERENCE: the 10GB bundle is valid for 30 days."


def judge_reply(payload: dict) -> Mock:
    response = Mock()
    response.choices = [Mock(message=Mock(content=json.dumps(payload)))]
    return response


def data(**overrides) -> EvaluationInput:
    values = {
        "input": '{"question": "How long is the 10GB bundle valid?"}',
        "output": "It costs GHS 90 and lasts 30 days.",
        "context": REFERENCE_CONTEXT,
        "input_variables": {
            "question": "How long is the 10GB bundle valid?",
            "context": SHOWN_CONTEXT,
        },
    }
    values.update(overrides)
    return EvaluationInput(**values)


async def run(evaluator, payload, item=None):
    with patch(
        "app.evaluation.judge.acompletion",
        new=AsyncMock(return_value=judge_reply(payload)),
    ) as completion:
        outcome = await evaluator.aevaluate(item or data())

    prompt = completion.call_args.kwargs["messages"][0]["content"]
    return outcome, prompt


@pytest.mark.asyncio
async def test_judges_against_context_shown_to_model_not_reference():
    evaluator = FaithfulnessEvaluator(model="judge")

    _, prompt = await run(
        evaluator,
        {"explanation": "", "supported_claims": ["a"], "unsupported_claims": []},
    )

    assert SHOWN_CONTEXT in prompt
    assert REFERENCE_CONTEXT not in prompt


@pytest.mark.asyncio
async def test_score_is_computed_from_claim_verdicts():
    evaluator = FaithfulnessEvaluator(model="judge", threshold=0.8)

    outcome, _ = await run(
        evaluator,
        {
            "explanation": "One claim is unsupported.",
            "supported_claims": ["costs GHS 90", "lasts 30 days"],
            "unsupported_claims": ["includes free calls"],
            # Ignored: the score comes from the claims.
            "score": 0.99,
        },
    )

    assert outcome.score == pytest.approx(2 / 3)
    assert outcome.passed is False
    assert outcome.details["claim_count"] == 3
    assert outcome.details["unsupported_claims"] == ["includes free calls"]


@pytest.mark.asyncio
async def test_answer_without_claims_is_faithful():
    evaluator = FaithfulnessEvaluator(model="judge")

    outcome, _ = await run(
        evaluator,
        {"explanation": "A refusal.", "supported_claims": [], "unsupported_claims": []},
    )

    assert outcome.score == 1.0
    assert outcome.passed is True


@pytest.mark.asyncio
async def test_missing_context_names_the_field():
    evaluator = FaithfulnessEvaluator(model="judge")

    with pytest.raises(ValueError, match="input.context"):
        await evaluator.aevaluate(data(input_variables={"question": "q"}))


@pytest.mark.asyncio
async def test_reference_context_alone_is_not_used():
    evaluator = FaithfulnessEvaluator(model="judge")

    with pytest.raises(ValueError, match="the context the model was shown"):
        await evaluator.aevaluate(
            data(input_variables={"question": "q"}, context="ground truth")
        )


@pytest.mark.asyncio
async def test_context_field_config_selects_another_variable():
    registry = EvaluatorRegistry()
    registry.register(FaithfulnessEvaluator(model="judge"))
    engine = EvaluationEngine(registry)

    item = data(
        input_variables={"question": "q", "passages": ["Passage one.", "Passage two."]}
    )

    with patch(
        "app.evaluation.judge.acompletion",
        new=AsyncMock(return_value=judge_reply(
            {"explanation": "", "supported_claims": ["x"], "unsupported_claims": []}
        )),
    ) as completion:
        [outcome] = await engine.run(
            item,
            ["faithfulness"],
            {"faithfulness": {"context_field": "passages"}},
        )

    prompt = completion.call_args.kwargs["messages"][0]["content"]
    assert "[1] Passage one." in prompt
    assert "[2] Passage two." in prompt
    assert outcome.details["context_field"] == "passages"


@pytest.mark.asyncio
async def test_claims_that_are_not_a_list_are_rejected():
    evaluator = FaithfulnessEvaluator(model="judge")

    with pytest.raises(ValueError, match="not a list"):
        await run(
            evaluator,
            {"explanation": "", "supported_claims": "all", "unsupported_claims": []},
        )


def test_format_context_handles_passage_objects():
    text = format_context([{"id": "d1", "text": "Alpha."}, {"content": "Beta."}, "Gamma."])

    assert text == "[1] Alpha.\n\n[2] Beta.\n\n[3] Gamma."
