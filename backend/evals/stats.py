"""Small deterministic statistics helpers for evaluation gates."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence


def bootstrap_rate_ci(
    values: Sequence[bool], *, samples: int = 2_000, seed: int = 0, confidence: float = 0.95,
) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    generator = random.Random(seed)
    size = len(values)
    rates = sorted(
        sum(generator.choice(values) for _ in range(size)) / size
        for _ in range(samples)
    )
    tail = (1.0 - confidence) / 2.0
    low = rates[int(tail * (samples - 1))]
    high = rates[int((1.0 - tail) * (samples - 1))]
    return round(low, 4), round(high, 4)


def slice_gate(slices: Mapping[str, Sequence[bool]], *, minimum: float) -> list[str]:
    failures: list[str] = []
    for name, values in sorted(slices.items()):
        if not values:
            continue
        rate = sum(values) / len(values)
        if rate < minimum:
            failures.append(f"slice {name} rate={rate:.4f} below {minimum}")
    return failures
