from decimal import Decimal

import pytest

from app.observability.cost import (
    TokenPricing,
    calculate_cost,
    aggregate_cost,
)


@pytest.fixture
def pricing():
    return TokenPricing(
        input_price_per_million=Decimal("2.00"),
        output_price_per_million=Decimal("8.00"),
    )


def test_calculates_model_cost(pricing):
    cost = calculate_cost(
        input_tokens=100_000,
        output_tokens=50_000,
        pricing=pricing,
    )

    # 100,000 x $2.00 / 1M = $0.20; 50,000 x $8.00 / 1M = $0.40.
    assert cost == Decimal("0.20") + Decimal("0.40")


def test_returns_none_when_token_usage_unknown(pricing):
    assert calculate_cost(
        input_tokens=None,
        output_tokens=100,
        pricing=pricing,
    ) is None


def test_rejects_negative_token_counts(pricing):
    with pytest.raises(ValueError):
        calculate_cost(
            input_tokens=-1,
            output_tokens=100,
            pricing=pricing,
        )


def test_aggregates_known_costs():
    total = aggregate_cost([
        Decimal("0.10"),
        Decimal("0.20"),
        None,
    ])

    assert total == Decimal("0.30")


def test_returns_none_when_all_costs_unknown():
    assert aggregate_cost([None, None]) is None