"""Bookmaker prices: the truth seen through noise, with a margin on top.

The close sits nearer the truth than the open (smaller noise), so the closing price is the benchmark
no model should expect to beat, as in real markets.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np

from pitchedge.world.model import OddsQuote
from pitchedge.world.params import WorldParams


def _softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max())
    return np.asarray(e / e.sum())


MIN_PRICE = 1.01  # books never offer less: a near-certain favourite plus margin would imply over 100%


def add_margin(p: np.ndarray, margin: float) -> tuple[float, ...]:
    """Decimal odds with a margin that weighs more on longshots (favourite-longshot bias)."""
    q = p * (1 + margin / 2) + margin / (2 * len(p))
    return tuple(max(MIN_PRICE, round(float(1 / x), 2)) for x in q)


def make_odds(
    rng: np.random.Generator,
    p_1x2: tuple[float, float, float],
    p_over: float,
    params: WorldParams,
    open_at: datetime,
    close_at: datetime,
) -> dict[str, dict[str, OddsQuote]]:
    p = np.array(p_1x2)
    close = _softmax(np.log(p) + rng.normal(0, params.close_logit_sd, 3))
    opening = _softmax(np.log(close) + rng.normal(0, params.open_close_logit_sd, 3))
    po = np.array([p_over, 1 - p_over])
    ou_close = _softmax(np.log(po) + rng.normal(0, params.close_logit_sd, 2))
    ou_open = _softmax(np.log(ou_close) + rng.normal(0, params.open_close_logit_sd, 2))
    return {
        "1x2": {
            "open": OddsQuote(add_margin(opening, params.margin_1x2_open), open_at),
            "close": OddsQuote(add_margin(close, params.margin_1x2), close_at),
        },
        "ou25": {
            "open": OddsQuote(add_margin(ou_open, params.margin_ou), open_at),
            "close": OddsQuote(add_margin(ou_close, params.margin_ou), close_at),
        },
    }
