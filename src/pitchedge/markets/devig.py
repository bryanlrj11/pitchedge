"""Margin removal: turn a bookmaker's decimal prices into fair probabilities.

`multiplicative` spreads the margin evenly; it over-prices favourites. `shin` models the margin as a
defence against a share `z` of informed money, which puts more of it on longshots; use it for fair prices.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def implied(odds: Sequence[float]) -> list[float]:
    """Raw 1/odds; they sum to the overround, not to 1."""
    return [1.0 / o for o in odds]


def overround(odds: Sequence[float]) -> float:
    return sum(implied(odds))


def multiplicative(odds: Sequence[float]) -> list[float]:
    pi = implied(odds)
    s = sum(pi)
    return [p / s for p in pi]


def _shin_probs(pi: Sequence[float], s: float, z: float) -> list[float]:
    return [(math.sqrt(z * z + 4.0 * (1.0 - z) * p * p / s) - z) / (2.0 * (1.0 - z)) for p in pi]


def shin(odds: Sequence[float], tol: float = 1e-13, max_iter: int = 200) -> tuple[list[float], float]:
    """Fair probabilities and Shin's z (bisection on sum(p(z)) = 1, which falls as z grows)."""
    pi = implied(odds)
    s = sum(pi)
    if s <= 1.0:
        return [p / s for p in pi], 0.0
    lo, hi = 0.0, 1.0 - 1e-9
    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        gap = sum(_shin_probs(pi, s, mid)) - 1.0
        if abs(gap) < tol:
            break
        lo, hi = (mid, hi) if gap > 0 else (lo, mid)
    z = (lo + hi) / 2.0
    p = _shin_probs(pi, s, z)
    total = sum(p)
    return [x / total for x in p], z
