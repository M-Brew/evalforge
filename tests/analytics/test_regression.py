from uuid import uuid4

from app.analytics.regression import (
    classify_regression,
    detect_regressions,
)


def test_detects_score_regression():
    result = classify_regression(
        baseline_score=0.90,
        candidate_score=0.80,
        baseline_passed=True,
        candidate_passed=True,
        threshold=0.05,
    )

    assert result[0] == "regression"


def test_detects_score_improvement():
    result = classify_regression(
        baseline_score=0.80,
        candidate_score=0.90,
        baseline_passed=False,
        candidate_passed=False,
        threshold=0.05,
    )

    assert result[0] == "improvement"


def test_detects_pass_to_fail_transition():
    result = classify_regression(
        baseline_score=0.90,
        candidate_score=0.89,
        baseline_passed=True,
        candidate_passed=False,
        threshold=0.05,
    )

    assert result[0] == "regression"


def test_detects_fail_to_pass_transition():
    result = classify_regression(
        baseline_score=0.50,
        candidate_score=0.51,
        baseline_passed=False,
        candidate_passed=True,
        threshold=0.05,
    )

    assert result[0] == "improvement"


def test_score_difference_within_threshold():
    result = classify_regression(
        baseline_score=0.90,
        candidate_score=0.88,
        baseline_passed=True,
        candidate_passed=True,
        threshold=0.05,
    )

    assert result[0] == "unchanged"


def test_missing_scores_and_pass_values_are_unclassified():
    result = classify_regression(
        baseline_score=None,
        candidate_score=None,
        baseline_passed=None,
        candidate_passed=None,
        threshold=0.05,
    )

    assert result is None


def test_detect_regressions_builds_report():
    example_id = uuid4()

    report = detect_regressions(
        [
            {
                "dataset_example_id": example_id,
                "evaluator_name": "faithfulness",
                "baseline_score": 0.95,
                "candidate_score": 0.80,
                "baseline_passed": True,
                "candidate_passed": True,
            }
        ],
        threshold=0.05,
    )

    assert report.total_regressions == 1
    assert report.total_improvements == 0
    assert report.regressions[0].evaluator_name == "faithfulness"