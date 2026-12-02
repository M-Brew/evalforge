import pytest

from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)
from app.evaluation.registry import EvaluatorRegistry


def test_register_and_retrieve_evaluator():

    registry = EvaluatorRegistry()

    evaluator = ExactMatchEvaluator()

    registry.register(evaluator)

    retrieved = registry.get("exact_match")

    assert retrieved is evaluator


def test_registry_rejects_duplicate_names():

    registry = EvaluatorRegistry()

    registry.register(
        ExactMatchEvaluator()
    )

    with pytest.raises(ValueError):
        registry.register(
            ExactMatchEvaluator()
        )


def test_registry_rejects_unknown_evaluator():

    registry = EvaluatorRegistry()

    with pytest.raises(ValueError):
        registry.get("unknown")


def test_registry_rejects_duplicate_names_in_get_many():

    registry = EvaluatorRegistry()

    registry.register(
        ExactMatchEvaluator()
    )

    with pytest.raises(ValueError):
        registry.get_many(
            ["exact_match", "exact_match"]
        )