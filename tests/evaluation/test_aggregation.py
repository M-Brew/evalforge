from app.evaluation.aggregation import aggregate_outcomes
from app.evaluation.contracts import EvaluationOutcome


def test_aggregate_outcomes():

    outcomes = [
        EvaluationOutcome(
            evaluator_name="metric_a",
            score=1.0,
            passed=True,
            explanation="Passed",
        ),
        EvaluationOutcome(
            evaluator_name="metric_a",
            score=0.5,
            passed=False,
            explanation="Failed",
        ),
        EvaluationOutcome(
            evaluator_name="metric_a",
            score=None,
            passed=None,
            explanation="Evaluation failed",
            details={"error": "Unavailable"},
        ),
    ]

    result = aggregate_outcomes(outcomes)

    assert result["total"] == 3
    assert result["successful"] == 2
    assert result["evaluation_errors"] == 1
    assert result["mean_score"] == 0.75
    assert result["pass_count"] == 1
    assert result["fail_count"] == 1
    assert result["pass_rate"] == 0.5


def test_aggregate_empty_results():

    result = aggregate_outcomes([])

    assert result["total"] == 0
    assert result["successful"] == 0
    assert result["mean_score"] is None
    assert result["pass_rate"] is None