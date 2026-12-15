from app.analytics.comparison import percentage_change

from app.schemas.comparisons import (
    OperationalRegressionItem,
    ExperimentSummaryComparison,
)


def detect_operational_regressions(
    summary: ExperimentSummaryComparison,
    latency_threshold: float = 20.0,
    cost_threshold: float = 20.0,
) -> list[OperationalRegressionItem]:

    regressions = []

    # Higher latency is worse.
    latency_change = summary.latency_change_percentage

    if (
        latency_change is not None
        and latency_change > latency_threshold
    ):
        regressions.append(
            OperationalRegressionItem(
                metric="average_latency",
                baseline_value=summary.baseline_avg_latency_ms,
                candidate_value=summary.candidate_avg_latency_ms,
                change_percentage=latency_change,
                threshold_percentage=latency_threshold,
                reason=(
                    "Candidate average latency increased "
                    "beyond the configured threshold."
                ),
            )
        )

    # Higher cost is worse.
    cost_change = summary.cost_change_percentage

    if (
        cost_change is not None
        and cost_change > cost_threshold
    ):
        regressions.append(
            OperationalRegressionItem(
                metric="estimated_cost",
                baseline_value=summary.baseline_estimated_cost,
                candidate_value=summary.candidate_estimated_cost,
                change_percentage=cost_change,
                threshold_percentage=cost_threshold,
                reason=(
                    "Candidate estimated cost increased "
                    "beyond the configured threshold."
                ),
            )
        )

    return regressions