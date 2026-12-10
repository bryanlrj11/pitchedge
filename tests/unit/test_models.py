from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy.stats import spearmanr

from pitchedge.models.dixon_coles import DixonColes
from pitchedge.models.grid import GRID_SIZE, assert_grid
from pitchedge.models.registry import MODELS


def _split(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    last = frame.season.max()
    return frame[frame.season < last], frame[frame.season == last]


@pytest.mark.parametrize("name", sorted(MODELS))
def test_every_model_obeys_grid_contract(name: str, small_frame: pd.DataFrame) -> None:
    train, test = _split(small_frame)
    model = MODELS[name]()
    assert model.name == name
    model.fit(train)
    grids = model.predict(test)
    assert grids.shape == (len(test), GRID_SIZE, GRID_SIZE)
    for g in grids:
        assert_grid(g)


@pytest.mark.parametrize("name", ["dixon_coles", "lightgbm", "neural_net"])
def test_models_deterministic(name: str, small_frame: pd.DataFrame) -> None:
    train, test = _split(small_frame)
    outs = []
    for _ in range(2):
        model = MODELS[name]()
        model.fit(train)
        outs.append(model.predict(test))
    np.testing.assert_allclose(outs[0], outs[1], atol=1e-10)


def test_dixon_coles_recovers_strengths() -> None:
    rng = np.random.default_rng(3)
    teams = np.arange(16)
    attack = rng.normal(0, 0.3, len(teams))
    defence = rng.normal(0, 0.3, len(teams))
    rows = []
    start = pd.Timestamp("2023-08-01", tz="UTC")
    for rep in range(10):  # 2,400 matches: at 960 a noisy draw can rank raw goals-for at only 0.83
        for h in teams:
            for a in teams:
                if h == a:
                    continue
                lam_h = np.exp(0.25 + 0.2 + attack[h] - defence[a])
                lam_a = np.exp(0.25 + attack[a] - defence[h])
                rows.append(
                    {
                        "match_id": len(rows),
                        "league_id": 1,
                        "season": 1,
                        "home_team_id": h,
                        "away_team_id": a,
                        "kickoff_utc": start + pd.Timedelta(days=rep * 7 + int(h) % 7),
                        "ft_home": rng.poisson(lam_h),
                        "ft_away": rng.poisson(lam_a),
                    }
                )
    dc = DixonColes()
    dc.fit(pd.DataFrame(rows))
    fitted_attack = [dc.attack[1][t] for t in teams]
    fitted_defence = [dc.defence[1][t] for t in teams]
    assert spearmanr(fitted_attack, attack).statistic > 0.9
    assert spearmanr(fitted_defence, defence).statistic > 0.9
