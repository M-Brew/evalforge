from app.analytics.operational_regression import (
    detect_operational_regressions,
)

from app.schemas.comparisons import (
    ExperimentSummaryComparison,
)


def make_summary():
    return ExperimentSummaryComparison(
        baseline_success_rate=100.0,
        candidate_success_rate=100.0,
        success_rate_delta=0.0,
        baseline_failed_examples=0,
        candidate_failed_examples=0,
        baseline_avg_latency_ms=1000.0,
        candidate_avg_latency_ms=1500.0,
        latency_change_percentage=50.0,
        baseline_p95_latency_ms=1500.0,
        candidate_p95_latency_ms=2000.0,
        baseline_input_tokens=1000,
        candidate_input_tokens=1200,
        baseline_output_tokens=500,
        candidate_output_tokens=600,
        baseline_estimated_cost=0.10,
        candidate_estimated_cost=0.15,
        cost_change_percentage=50.0,
    )


def test_detects_latency_and_cost_regressions():
    regressions = detect_operational_regressions(
        make_summary(),
        latency_threshold=20,
        cost_threshold=20,
    )

    metrics = {item.metric for item in regressions}

    assert metrics == {
        "average_latency",
        "estimated_cost",
    }


def test_does_not_flag_changes_within_threshold():
    regressions = detect_operational_regressions(
        make_summary(),
        latency_threshold=60,
        cost_threshold=60,
    )

    assert regressions == []