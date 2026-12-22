"""Baseline: every match in a league gets that league's average home and away goals."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pitchedge.models.grid import grids_from_rates


class BaseRates:
    name = "base_rates"
    refit_in_season = True  # no as-of inputs: walk-forward refits it through the test season

    def fit(self, train: pd.DataFrame) -> None:
        g = train.groupby("league_id")[["ft_home", "ft_away"]].mean()
        self.rates = {int(k): (float(r.ft_home), float(r.ft_away)) for k, r in g.iterrows()}
        self.overall = (float(train.ft_home.mean()), float(train.ft_away.mean()))

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        rates = np.array([self.rates.get(int(lg), self.overall) for lg in test.league_id]).reshape(-1, 2)
        return grids_from_rates(rates[:, 0], rates[:, 1])
