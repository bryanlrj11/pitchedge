from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pitchedge.models import registry
from pitchedge.models.gbm import LightGbm
from pitchedge.tuning.search import tune


def test_tuning_never_sees_test_season(small_frame: pd.DataFrame, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, set[int]] = {"fit": set(), "predict": set()}

    class Spy(LightGbm):
        def fit(self, train: pd.DataFrame) -> None:
            seen["fit"] |= set(train.season)
            super().fit(train)

        def predict(self, test: pd.DataFrame) -> np.ndarray:
            seen["predict"] |= set(test.season)
            return super().predict(test)

    monkeypatch.setitem(registry.MODELS, "lightgbm", Spy)
    train = small_frame[small_frame.season <= 3]
    params = tune("lightgbm", train, n_trials=3, seed=0)
    assert seen["fit"] == {1, 2} and seen["predict"] == {3}
    assert set(params) == {"n_estimators", "learning_rate", "num_leaves", "min_child_samples"}
    assert tune("lightgbm", train, n_trials=3, seed=0) == params  # seeded


def test_untunable_model_returns_defaults(small_frame: pd.DataFrame) -> None:
    assert tune("base_rates", small_frame[small_frame.season <= 3], n_trials=2) == {}


def test_net_has_a_search_space(small_frame: pd.DataFrame) -> None:
    params = tune("neural_net", small_frame[small_frame.season <= 3], n_trials=2, seed=0)
    assert set(params) == {"lr", "weight_decay", "hidden"}


def test_walk_forward_tunes_on_training_seasons_only(
    small_frame: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pitchedge.evaluation import walkforward

    calls: list[tuple[str, int, int]] = []
    built: list[dict[str, object]] = []

    def fake_tune(model: str, train: pd.DataFrame, n_trials: int, seed: int) -> dict[str, object]:
        calls.append((model, int(train.season.max()), n_trials))
        return {"num_leaves": 9}

    class Spy(LightGbm):
        def __init__(self, **params: object) -> None:
            built.append(params)
            super().__init__(**params)  # type: ignore[arg-type]

    monkeypatch.setattr(walkforward, "tune", fake_tune)
    monkeypatch.setitem(walkforward.MODELS, "lightgbm", Spy)
    walkforward.run_frame(small_frame, ["lightgbm", "base_rates"], (3,), tune_trials=2)
    assert calls == [("lightgbm", 2, 2)]  # tuned once, on seasons before 3; base_rates has no space
    assert built == [{"num_leaves": 9}]
