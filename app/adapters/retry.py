import random


def backoff_delay(
    attempt: int,
    *,
    base_seconds: float,
    max_seconds: float,
) -> float:
    """
    Exponential backoff with jitter for retry number ``attempt``
    (1-based): about base, 2 x base, 4 x base..., at most
    max_seconds, each picked at random from its upper half so
    workers retrying together spread out.
    """

    ceiling = min(
        base_seconds * (2 ** (attempt - 1)),
        max_seconds,
    )

    return random.uniform(ceiling / 2, ceiling)
