"""Known-answer test: the residual test must find the planted congestion effect and nothing without it."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from frames import world_frame
from scipy.optimize import minimize

from pitchedge.evaluation.residual import residual_test
from pitchedge.markets.devig import shin
from pitchedge.markets.grid import one_x_two
from pitchedge.models.dixon_coles import DixonColes
from pitchedge.models.elo_model import EloModel
from pitchedge.models.grid import grids_from_rates


def _rest_factor(log_rate: np.ndarray, flag: np.ndarray, goals: np.ndarray) -> float:
    """Poisson fit of goals on a both-teams-rested-under-4-days flag, with the model's log rate as offset."""

    def nll(b: np.ndarray) -> tuple[float, np.ndarray]:
        mu = np.exp(log_rate + b[0] * flag)
        return float((mu - goals * (log_rate + b[0] * flag)).sum()), np.array([((mu - goals) * flag).sum()])

    return float(minimize(nll, np.zeros(1), jac=True).x[0])


def _model_probs(frame: pd.DataFrame) -> pd.DataFrame:
    """Walk forward by season: Elo + Dixon-Coles rates, scaled by a rest-day factor fitted on past seasons."""
    out = []
    for season in sorted(frame.season.unique())[1:]:
        train, test = frame[frame.season < season], frame[frame.season == season]
        dc, elo = DixonColes(), EloModel()
        dc.fit(train)
        elo.fit(train)
        flag = lambda d: ((d.rest_home < 4) & (d.rest_away < 4)).to_numpy(float)  # noqa: E731
        h_tr, a_tr, _ = dc.rates(train)
        bh = _rest_factor(np.log(h_tr), flag(train), train.ft_home.to_numpy(float))
        ba = _rest_factor(np.log(a_tr), flag(train), train.ft_away.to_numpy(float))
        h, a, rho = dc.rates(test)
        f = flag(test)
        grids = grids_from_rates(h * np.exp(bh * f), a * np.exp(ba * f), float(np.mean(rho)))
        p = (
            np.array([one_x_two(g) for g in grids]) + np.array([one_x_two(g) for g in elo.predict(test)])
        ) / 2
        out.append(test.assign(m_h=p[:, 0], m_d=p[:, 1], m_a=p[:, 2]))
    return pd.concat(out)


@pytest.mark.slow
@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("planted", [True, False])
def test_residual_known_answer(seed: int, planted: bool) -> None:
    d = _model_probs(world_frame(seed, small=False, planted=planted)).dropna(subset=["close_1"])
    close = np.array([shin([r.close_1, r.close_2, r.close_3])[0] for r in d.itertuples()])
    outcome = np.where(d.ft_home > d.ft_away, 0, np.where(d.ft_home == d.ft_away, 1, 2))
    res = residual_test(close, d[["m_h", "m_d", "m_a"]].to_numpy(), outcome, d.season.to_numpy())
    assert res.verdict == ("ADDS INFO" if planted else "NO SIGNAL"), res
