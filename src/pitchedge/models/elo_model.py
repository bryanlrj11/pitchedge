"""Elo -> goals: per league, log rate = a + b * (Elo difference / 400), by Poisson maximum likelihood."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from pitchedge.models.grid import grids_from_rates


def _poisson_fit(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    def nll(w: np.ndarray) -> tuple[float, np.ndarray]:
        eta = w[0] + w[1] * x
        mu = np.exp(eta)
        r = mu - y
        return float((mu - y * eta).sum()), np.array([r.sum(), (r * x).sum()])

    start = np.array([np.log(max(y.mean(), 1e-3)), 0.0])
    return np.asarray(minimize(nll, start, jac=True, method="L-BFGS-B").x)


class EloModel:
    name = "elo"

    def fit(self, train: pd.DataFrame) -> None:
        self.coef: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        for lg, d in train.groupby("league_id"):
            x = d.elo_diff.to_numpy(float) / 400.0
            self.coef[int(lg)] = (
                _poisson_fit(x, d.ft_home.to_numpy(float)),
                _poisson_fit(-x, d.ft_away.to_numpy(float)),
            )
        x = train.elo_diff.to_numpy(float) / 400.0
        self.overall = (
            _poisson_fit(x, train.ft_home.to_numpy(float)),
            _poisson_fit(-x, train.ft_away.to_numpy(float)),
        )

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        lam_h, lam_a = np.empty(len(test)), np.empty(len(test))
        for i, (lg, diff) in enumerate(
            zip(test.league_id, test.elo_diff.to_numpy(float) / 400.0, strict=True)
        ):
            wh, wa = self.coef.get(int(lg), self.overall)
            lam_h[i] = np.exp(wh[0] + wh[1] * diff)
            lam_a[i] = np.exp(wa[0] - wa[1] * diff)
        return grids_from_rates(lam_h, lam_a)
