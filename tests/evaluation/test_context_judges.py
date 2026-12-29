import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.context_judges import (
    ContextPrecisionEvaluator,
    ContextRecallEvaluator,
    average_precision,
)
from app.evaluation.judge import judge_json
from app.evaluation.registry import EvaluatorRegistry


PASSAGES = [
    {"id": "d1", "text": "The 10GB bundle costs GHS 90."},
    {"id": "d2", "text": "The 1GB bundle is valid for 7 days."},
    {"id": "d3", "text": "Roaming must be activated with *135#."},
]


def reply(payload) -> Mock:
    response = Mock()
    response.choices = [Mock(message=Mock(content=json.dumps(payload)))]
    return response


def data(**overrides) -> EvaluationInput:
    values = {
        "input": "{}",
        "output": "",
        "reference": "The 1GB bundle is valid for 7 days.",
        "input_variables": {
            "question": "How long is the 1GB bundle valid?",
            "context": PASSAGES,
        },
    }
    values.update(overrides)
    return EvaluationInput(**values)


async def run(evaluator, payload, item=None):
    with patch(
        "app.evaluation.judge.acompletion",
        new=AsyncMock(return_value=reply(payload)),
    ) as completion:
        outcome = await evaluator.aevaluate(item or data())

    prompt = (
        completion.call_args.kwargs["messages"][0]["content"]
        if completion.call_args
        else None
    )
    return outcome, prompt


def verdicts(*relevant):
    return {
        "verdicts": [
            {"passage": rank, "relevant": value, "reason": f"r{rank}"}
            for rank, value in enumerate(relevant, start=1)
        ]
    }


@pytest.mark.parametrize(
    ("ranks", "expected"),
    [
        ([1, 2], 1.0),
        ([2], 0.5),
        ([1, 3], (1 + 2 / 3) / 2),
        ([], 0.0),
    ],
)
def test_average_precision(ranks, expected):
    assert average_precision(ranks) == pytest.approx(expected)


@pytest.mark.asyncio
async def test_precision_scores_rank_of_relevant_passages():
    outcome, prompt = await run(
        ContextPrecisionEvaluator(model="judge"),
        verdicts(False, True, False),
    )

    assert outcome.score == pytest.approx(0.5)
    assert outcome.passed is True  # default threshold 0.5
    assert outcome.details["verdicts"][1] == {
        "rank": 2, "id": "d2", "relevant": True, "reason": "r2",
    }
    assert "[2] The 1GB bundle is valid for 7 days." in prompt
    assert "The 1GB bundle is valid for 7 days." in prompt  # reference


@pytest.mark.asyncio
async def test_judge_prompt_shows_context_once():
    _, prompt = await run(
        ContextPrecisionEvaluator(model="judge"),
        verdicts(True, True, True),
    )

    assert prompt.count("The 10GB bundle costs GHS 90.") == 1
    assert '"question": "How long is the 1GB bundle valid?"' in prompt


@pytest.mark.asyncio
async def test_precision_only_judges_top_k():
    outcome, prompt = await run(
        ContextPrecisionEvaluator(model="judge", k=2),
        verdicts(True, False),
    )

    assert "Roaming" not in prompt
    assert len(outcome.details["verdicts"]) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"verdicts": "all relevant"}, "list of verdicts"),
        (verdicts(True, True), "no verdict for passage\\(s\\) 3"),
        ({"verdicts": verdicts(True, True, True)["verdicts"] + [{"passage": 4, "relevant": True}]}, "passage 4"),
        ({"verdicts": [{"passage": 1, "relevant": True}] * 2 + [{"passage": 2, "relevant": True}, {"passage": 3, "relevant": True}]}, "two verdicts"),
        ({"verdicts": [{"passage": 1, "relevant": "yes"}]}, "true/false"),
        ({"verdicts": [{"passage": True, "relevant": True}]}, "not shown"),
    ],
)
async def test_precision_rejects_malformed_verdicts(payload, message):
    with pytest.raises(ValueError, match=message):
        await run(ContextPrecisionEvaluator(model="judge"), payload)


@pytest.mark.asyncio
async def test_recall_scores_supported_statements():
    outcome, _ = await run(
        ContextRecallEvaluator(model="judge"),
        {
            "statements": [
                {"statement": "The 1GB bundle exists.", "supporting_passages": [2]},
                {"statement": "It is valid for 7 days.", "supporting_passages": [2, 2]},
                {"statement": "It costs GHS 12.", "supporting_passages": []},
            ]
        },
    )

    assert outcome.score == pytest.approx(2 / 3)
    assert outcome.passed is False  # default threshold 0.8
    assert outcome.details["missing_statements"] == ["It costs GHS 12."]
    assert outcome.details["statements"][1]["supporting_passages"] == [2]


@pytest.mark.asyncio
async def test_recall_rejects_citations_of_passages_not_shown():
    with pytest.raises(ValueError, match="not shown"):
        await run(
            ContextRecallEvaluator(model="judge", k=1),
            {"statements": [{"statement": "x", "supporting_passages": [2]}]},
        )


@pytest.mark.asyncio
async def test_recall_with_no_statements_is_not_applicable():
    outcome, _ = await run(
        ContextRecallEvaluator(model="judge"),
        {"statements": [{"statement": "  ", "supporting_passages": []}]},
    )

    assert outcome.is_not_applicable


@pytest.mark.asyncio
async def test_recall_requires_a_reference_answer():
    evaluator = ContextRecallEvaluator(model="judge")

    with pytest.raises(ValueError, match="reference answer"):
        await evaluator.aevaluate(data(reference=None))

    with pytest.raises(ValueError, match="reference answer"):
        evaluator.check_example(data(reference=None))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "labels",
    [{"relevant_doc_ids": {}}, {"metadata": {"answerable": False}}],
)
@pytest.mark.parametrize("evaluator_class", [ContextPrecisionEvaluator, ContextRecallEvaluator])
async def test_nothing_to_retrieve_is_not_applicable_without_a_judge_call(labels, evaluator_class):
    outcome, prompt = await run(
        evaluator_class(model="judge"),
        {},
        data(reference=None, **labels),
    )

    assert outcome.is_not_applicable
    assert prompt is None


@pytest.mark.parametrize("evaluator_class", [ContextPrecisionEvaluator, ContextRecallEvaluator])
def test_check_example_requires_context(evaluator_class):
    with pytest.raises(ValueError, match="input.context"):
        evaluator_class(model="judge").check_example(
            data(input_variables={"question": "q"})
        )


@pytest.mark.asyncio
async def test_config_sets_k_threshold_and_context_field():
    registry = EvaluatorRegistry()
    registry.register(ContextPrecisionEvaluator(model="judge"))
    engine = EvaluationEngine(registry)

    item = data(input_variables={"question": "q", "passages": PASSAGES})

    with patch(
        "app.evaluation.judge.acompletion",
        new=AsyncMock(return_value=reply(verdicts(False, True))),
    ):
        [outcome] = await engine.run(
            item,
            ["context_precision"],
            {"context_precision": {"k": 2, "threshold": 0.9, "context_field": "passages"}},
        )

    assert outcome.score == pytest.approx(0.5)
    assert outcome.passed is False
    assert outcome.details["k"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "message"),
    [("", "empty"), ("not json", "invalid JSON"), ("[1, 2]", "not an object")],
)
async def test_judge_json_rejects_bad_replies(content, message):
    response = Mock()
    response.choices = [Mock(message=Mock(content=content))]

    with patch("app.evaluation.judge.acompletion", new=AsyncMock(return_value=response)):
        with pytest.raises(ValueError, match=message):
            await judge_json(model="m", api_key=None, prompt="p", judge_name="x")
