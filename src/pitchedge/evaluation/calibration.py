"""Calibration: reliability bins and the logistic slope/intercept of outcomes on logit(p)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import minimize


@dataclass(frozen=True)
class Bin:
    lo: float
    hi: float
    n: int
    mean_p: float
    freq: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def reliability(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[Bin]:
    """Equal-count bins of the forecast, with mean forecast and observed frequency in each."""
    p, y = np.asarray(p, dtype=float), np.asarray(y, dtype=float)
    order = np.argsort(p, kind="stable")
    out = []
    for chunk in np.array_split(order, bins):
        if len(chunk) == 0:
            continue
        out.append(
            Bin(
                float(p[chunk].min()),
                float(p[chunk].max()),
                len(chunk),
                float(p[chunk].mean()),
                float(y[chunk].mean()),
            )
        )
    return out


def slope_intercept(p: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """(intercept, slope) of logit P(y) = a + b * logit(p). Calibrated forecasts give (0, 1)."""
    p = np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)
    x, y = np.log(p / (1 - p)), np.asarray(y, dtype=float)

    def nll(w: np.ndarray) -> tuple[float, np.ndarray]:
        eta = w[0] + w[1] * x
        q = 1 / (1 + np.exp(-eta))
        r = q - y
        return float(np.sum(np.logaddexp(0, eta) - y * eta)), np.array([r.sum(), (r * x).sum()])

    w = minimize(nll, np.array([0.0, 1.0]), jac=True, method="L-BFGS-B").x
    return float(w[0]), float(w[1])
