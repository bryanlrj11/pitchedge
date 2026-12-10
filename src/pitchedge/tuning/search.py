"""Optuna TPE search. Inner split: the last training season is the validation set, earlier ones train.

The caller passes only training seasons, so the test season can never leak into a choice.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import optuna
import pandas as pd

from pitchedge.evaluation.metrics import rps
from pitchedge.markets.grid import one_x_two
from pitchedge.models import registry

Space = Callable[[optuna.Trial], dict[str, Any]]

SPACES: dict[str, Space] = {
    "lightgbm": lambda t: {
        "n_estimators": t.suggest_int("n_estimators", 100, 600, step=50),
        "learning_rate": t.suggest_float("learning_rate", 0.01, 0.1, log=True),
        "num_leaves": t.suggest_int("num_leaves", 7, 31),
        "min_child_samples": t.suggest_int("min_child_samples", 20, 80, step=5),
    },
    "neural_net": lambda t: {
        "lr": t.suggest_float("lr", 1e-3, 1e-2, log=True),
        "weight_decay": t.suggest_float("weight_decay", 1e-6, 1e-3, log=True),
        "hidden": t.suggest_categorical("hidden", [16, 32, 64]),
    },
}


def outcome(d: pd.DataFrame) -> np.ndarray:
    return np.where(d.ft_home > d.ft_away, 0, np.where(d.ft_home == d.ft_away, 1, 2))


def tune(model: str, train: pd.DataFrame, n_trials: int = 20, seed: int = 0) -> dict[str, Any]:
    space = SPACES.get(model)
    played = train[train.ft_home.notna()]
    if space is None or played.season.nunique() < 2:
        return {}
    last = played.season.max()
    inner_train, inner_val = played[played.season < last], played[played.season == last]
    y = outcome(inner_val)

    def objective(trial: optuna.Trial) -> float:
        m = registry.MODELS[model](**space(trial))
        m.fit(inner_train)
        probs = np.array([one_x_two(g) for g in m.predict(inner_val)])
        return float(rps(probs, y).mean())

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed))
    study.optimize(objective, n_trials=n_trials)
    return dict(study.best_params)
