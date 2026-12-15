from statistics import mean
from typing import Any


def average(values: list[float | int]) -> float | None:
    if not values:
        return None

    return round(float(mean(values)), 4)


def percentile(
    values: list[float | int],
    percentile_value: float,
) -> float | None:
    """
    Calculate a nearest-rank percentile.

    percentile_value must be between 0 and 100.
    """

    if not values:
        return None

    if not 0 <= percentile_value <= 100:
        raise ValueError(
            "Percentile must be between 0 and 100."
        )

    ordered = sorted(values)

    index = max(
        0,
        int(
            (percentile_value / 100) * len(ordered)
        + 0.999999
        ) - 1,
    )

    return round(float(ordered[index]), 2)


def percentage_change(
    baseline: float | int | None,
    candidate: float | int | None,
) -> float | None:
    """
    Calculate relative percentage change.

    A zero or missing baseline makes the percentage
    undefined.
    """

    if baseline is None or candidate is None:
        return None

    if baseline == 0:
        return None

    return round(
        ((candidate - baseline) / baseline) * 100,
        2,
    )


def calculate_pass_rate(
    values: list[bool | None],
) -> float | None:
    """
    Calculate the pass percentage from available
    pass/fail results.

    Unknown pass values are excluded.
    """

    known = [
        value for value in values
        if value is not None
    ]

    if not known:
        return None

    passed = sum(value is True for value in known)

    return round(
        (passed / len(known)) * 100,
        2,
    )


def aggregate_evaluations(
    results: list[Any],
) -> dict[str, dict]:
    """
    Group evaluator results and calculate
    averages and pass rates.
    """

    grouped: dict[str, list[Any]] = {}

    for result in results:
        grouped.setdefault(
            result.evaluator_name,
            [],
        ).append(result)

    aggregated = {}

    for evaluator_name, evaluator_results in grouped.items():
        scores = [
            float(result.score)
            for result in evaluator_results
            if result.score is not None
        ]

        passed_values = [
            result.passed
            for result in evaluator_results
        ]

        aggregated[evaluator_name] = {
            "average": average(scores),
            "pass_rate": calculate_pass_rate(
                passed_values
            ),
            "sample_count": len(scores),
            "pass_sample_count": sum(
                value is not None
                for value in passed_values
            ),
        }

    return aggregated