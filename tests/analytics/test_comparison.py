import pytest

from app.analytics.comparison import (
    average,
    percentile,
    percentage_change,
    calculate_pass_rate,
)


def test_average():
    assert average([0.7, 0.8, 0.9]) == 0.8


def test_average_empty_values():
    assert average([]) is None


def test_percentile():
    assert percentile(
        [100, 200, 300, 400, 500],
        95,
    ) == 500.0


def test_percentage_change_increase():
    assert percentage_change(100, 120) == 20.0


def test_percentage_change_decrease():
    assert percentage_change(100, 80) == -20.0


def test_percentage_change_zero_baseline():
    assert percentage_change(0, 20) is None


def test_pass_rate():
    assert calculate_pass_rate(
        [True, True, False, True]
    ) == 75.0


def test_pass_rate_ignores_unknown_values():
    assert calculate_pass_rate(
        [True, False, None]
    ) == 50.0


def test_pass_rate_without_known_values():
    assert calculate_pass_rate(
        [None, None]
    ) is None


def test_invalid_percentile():
    with pytest.raises(ValueError):
        percentile([1, 2, 3], 110)