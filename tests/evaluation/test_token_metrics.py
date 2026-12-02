import pytest

from app.evaluation.contracts import EvaluationInput
from app.evaluation.evaluators.token_metrics import (
    TokenF1Evaluator,
    calculate_token_metrics,
)


def test_token_metrics_calculate_correctly():

    metrics = calculate_token_metrics(
        generated="Accra is the capital of Nigeria",
        reference="Accra is the capital of Ghana",
    )

    assert metrics["true_positives"] == 5
    assert metrics["false_positives"] == 1
    assert metrics["false_negatives"] == 1

    assert metrics["precision"] == pytest.approx(
        5 / 6
    )

    assert metrics["recall"] == pytest.approx(
        5 / 6
    )

    assert metrics["f1"] == pytest.approx(
        5 / 6
    )


def test_token_metrics_handle_empty_generated_answer():

    metrics = calculate_token_metrics(
        generated="",
        reference="Accra",
    )

    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0


def test_token_metrics_handle_empty_reference():

    metrics = calculate_token_metrics(
        generated="Accra",
        reference="",
    )

    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0


def test_token_metrics_account_for_repeated_words():

    metrics = calculate_token_metrics(
        generated="Ghana Ghana Ghana",
        reference="Ghana",
    )

    assert metrics["true_positives"] == 1
    assert metrics["false_positives"] == 2
    assert metrics["false_negatives"] == 0


def test_token_f1_requires_reference():

    evaluator = TokenF1Evaluator()

    data = EvaluationInput(
        input="Capital of Ghana?",
        output="Accra",
    )

    with pytest.raises(ValueError):
        evaluator.evaluate(data)