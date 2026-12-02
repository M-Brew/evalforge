import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)


def test_exact_match_success():

    evaluator = ExactMatchEvaluator()

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
        reference="Accra",
    )

    result = evaluator.evaluate(data)

    assert result.score == 1.0
    assert result.passed is True


def test_exact_match_is_case_insensitive_by_default():

    evaluator = ExactMatchEvaluator()

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
        reference="ACCRA",
    )

    result = evaluator.evaluate(data)

    assert result.passed is True


def test_exact_match_can_be_case_sensitive():

    evaluator = ExactMatchEvaluator(
        case_sensitive=True,
    )

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
        reference="ACCRA",
    )

    result = evaluator.evaluate(data)

    assert result.passed is False


def test_exact_match_fails_for_different_answers():

    evaluator = ExactMatchEvaluator()

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Lagos",
        reference="Accra",
    )

    result = evaluator.evaluate(data)

    assert result.score == 0.0
    assert result.passed is False


def test_exact_match_requires_reference():

    evaluator = ExactMatchEvaluator()

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
    )

    with pytest.raises(ValueError):
        evaluator.evaluate(data)