from app.schemas.comparisons import (
    RegressionItem,
    RegressionReport,
)


def classify_regression(
    *,
    baseline_score: float | None,
    candidate_score: float | None,
    baseline_passed: bool | None,
    candidate_passed: bool | None,
    threshold: float,
) -> tuple[str, str] | None:
    """
    Classify a paired evaluator result.

    Assumption: higher scores are better.
    """

    # A clear pass-to-fail transition is a regression.
    if (
        baseline_passed is True
        and candidate_passed is False
    ):
        return (
            "regression",
            "Evaluator changed from pass to fail.",
        )

    # A clear fail-to-pass transition is an improvement.
    if (
        baseline_passed is False
        and candidate_passed is True
    ):
        return (
            "improvement",
            "Evaluator changed from fail to pass.",
        )

    if (
        baseline_score is None
        or candidate_score is None
    ):
        return None

    delta = candidate_score - baseline_score

    if delta <= -threshold:
        return (
            "regression",
            "Candidate score decreased beyond threshold.",
        )

    if delta >= threshold:
        return (
            "improvement",
            "Candidate score increased beyond threshold.",
        )

    return (
        "unchanged",
        "Score difference is within threshold.",
    )


def detect_regressions(
    paired_results: list[dict],
    threshold: float = 0.05,
) -> RegressionReport:

    regressions = []
    improvements = []
    unchanged = 0

    for item in paired_results:
        classification = classify_regression(
            baseline_score=item["baseline_score"],
            candidate_score=item["candidate_score"],
            baseline_passed=item["baseline_passed"],
            candidate_passed=item["candidate_passed"],
            threshold=threshold,
        )

        if classification is None:
            continue

        category, reason = classification

        if category == "unchanged":
            unchanged += 1
            continue

        regression_item = RegressionItem(
            dataset_example_id=item["dataset_example_id"],
            evaluator_name=item["evaluator_name"],
            baseline_score=item["baseline_score"],
            candidate_score=item["candidate_score"],
            score_delta=(
                None
                if (
                    item["baseline_score"] is None
                    or item["candidate_score"] is None
                )
                else round(
                    item["candidate_score"]
                    - item["baseline_score"],
                    4,
                )
            ),
            baseline_passed=item["baseline_passed"],
            candidate_passed=item["candidate_passed"],
            reason=reason,
        )

        if category == "regression":
            regressions.append(regression_item)
        else:
            improvements.append(regression_item)

    return RegressionReport(
        total_regressions=len(regressions),
        total_improvements=len(improvements),
        total_unchanged=unchanged,
        regressions=regressions,
        improvements=improvements,
    )