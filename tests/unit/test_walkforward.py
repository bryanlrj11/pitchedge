"""Walk-forward refits: rating models without as-of inputs are refitted through the test season."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pitchedge.evaluation import walkforward
from pitchedge.models.base_rates import BaseRates
from pitchedge.models.dixon_coles import DixonColes
from pitchedge.models.elo_model import EloModel


def _spy(base: type, fits: list[pd.DataFrame], predicts: list[pd.DataFrame]) -> type:
    class Spy(base):  # type: ignore[valid-type, misc]
        def fit(self, train: pd.DataFrame) -> None:
            fits.append(train)
            super().fit(train)

        def predict(self, test: pd.DataFrame) -> np.ndarray:
            predicts.append(test)
            return super().predict(test)

    return Spy


def test_static_models_refit_in_season() -> None:
    assert DixonColes.refit_in_season and BaseRates.refit_in_season
    assert not getattr(EloModel, "refit_in_season", False)  # Elo reads as-of features already


def test_refit_uses_only_results_known_before_each_block(
    small_frame: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    fits: list[pd.DataFrame] = []
    predicts: list[pd.DataFrame] = []
    monkeypatch.setitem(walkforward.MODELS, "base_rates", _spy(BaseRates, fits, predicts))
    preds = walkforward.run_frame(small_frame, ["base_rates"], (3,))

    assert len(fits) > 3  # refitted through the season, not once
    assert sorted(preds.match_id) == sorted(small_frame[small_frame.season == 3].match_id)  # once each
    for train, test in zip(fits, predicts, strict=True):
        first_kickoff = test.kickoff_utc.min()
        assert (
            train.known_at < first_kickoff
        ).all()  # no result known at or after the block's first kick-off
        assert (train.season <= 3).all() and train.ft_home.notna().all()
    later = fits[-1]
    assert (later.season == 3).any()  # late blocks learn from the test season's earlier results
    assert len(later) > len(fits[0])


def test_as_of_models_fit_once_per_season(small_frame: pd.DataFrame, monkeypatch: pytest.MonkeyPatch) -> None:
    fits: list[pd.DataFrame] = []
    monkeypatch.setitem(walkforward.MODELS, "elo", _spy(EloModel, fits, []))
    walkforward.run_frame(small_frame, ["elo"], (3, 4))
    assert len(fits) == 2
