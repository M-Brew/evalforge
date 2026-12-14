from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class TokenPricing:
    input_price_per_million: Decimal
    output_price_per_million: Decimal
    currency: str = "USD"


def calculate_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    pricing: TokenPricing,
) -> Decimal | None:
    """
    Estimate model cost from token usage.

    Returns None when token usage is unavailable.
    """

    if input_tokens is None or output_tokens is None:
        return None

    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts cannot be negative.")

    million = Decimal("1000000")

    input_cost = (
        Decimal(input_tokens)
        * pricing.input_price_per_million
        / million
    )

    output_cost = (
        Decimal(output_tokens)
        * pricing.output_price_per_million
        / million
    )

    return input_cost + output_cost


def aggregate_cost(costs: list[Decimal | None]) -> Decimal | None:
    """
    Aggregate known costs.

    Returns None if every cost is unknown.
    """

    known_costs = [
        cost for cost in costs
        if cost is not None
    ]

    if not known_costs:
        return None

    return sum(known_costs, Decimal("0"))