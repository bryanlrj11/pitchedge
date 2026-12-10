"""LightGBM: two Poisson regressors (home goals, away goals) on the as-of feature columns."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from pitchedge.db.tables import FEATURE_COLUMNS
from pitchedge.models.grid import grids_from_rates

DEFAULTS: dict[str, Any] = {
    "n_estimators": 300,
    "learning_rate": 0.03,
    "num_leaves": 15,
    "min_child_samples": 40,
}


class LightGbm:
    name = "lightgbm"

    def __init__(self, seed: int = 7, **params: Any) -> None:
        self.params = {
            **DEFAULTS,
            **params,
            "objective": "poisson",
            "random_state": seed,
            "deterministic": True,
            "force_row_wise": True,
            "n_jobs": 1,
            "verbose": -1,
        }

    def fit(self, train: pd.DataFrame) -> None:
        x = train[list(FEATURE_COLUMNS)].astype(float)
        self.home = lgb.LGBMRegressor(**self.params).fit(x, train.ft_home)
        self.away = lgb.LGBMRegressor(**self.params).fit(x, train.ft_away)

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        x = test[list(FEATURE_COLUMNS)].astype(float)
        return grids_from_rates(np.asarray(self.home.predict(x)), np.asarray(self.away.predict(x)))
