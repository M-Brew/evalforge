from statistics import mean
from typing import Sequence

from app.evaluation.contracts import EvaluationOutcome


def aggregate_outcomes(
    outcomes: Sequence[EvaluationOutcome],
) -> dict:
    """
    Summarise outcomes. An outcome the metric does not apply to
    (not_applicable) is counted on its own: it is not an
    evaluator error, and it is left out of the mean score and
    pass rate.
    """

    not_applicable = [
        outcome
        for outcome in outcomes
        if outcome.is_not_applicable
    ]

    applicable = [
        outcome
        for outcome in outcomes
        if not outcome.is_not_applicable
    ]

    successful = [
        outcome
        for outcome in applicable
        if outcome.score is not None
    ]

    failed = [
        outcome
        for outcome in applicable
        if outcome.score is None
    ]

    scores = [
        outcome.score
        for outcome in successful
        if outcome.score is not None
    ]

    pass_count = sum(
        outcome.passed is True
        for outcome in successful
    )

    fail_count = sum(
        outcome.passed is False
        for outcome in successful
    )

    return {
        "total": len(outcomes),
        "successful": len(successful),
        "evaluation_errors": len(failed),
        "not_applicable": len(not_applicable),
        "mean_score": (
            mean(scores)
            if scores
            else None
        ),
        "pass_count": pass_count,
        "fail_count": fail_count,
        "pass_rate": (
            pass_count / (pass_count + fail_count)
            if pass_count + fail_count > 0
            else None
        ),
    }
