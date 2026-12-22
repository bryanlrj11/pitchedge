"""Dixon-Coles: per-league attack and defence ratings, home advantage and a low-score correction (rho).

Fitted by time-weighted maximum likelihood (weight exp(-xi * days before the last training match),
xi = 0.0019/day) with scipy's L-BFGS-B and an exact gradient. log home rate = mu + home + att[h] - def[a];
log away rate = mu + att[a] - def[h]. A small penalty keeps mean attack and defence at zero.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from pitchedge.models.grid import grids_from_rates

XI = 0.0019
RHO_BOUNDS = (-0.2, 0.2)
CENTRE_PENALTY = 10.0


def _fit_league(
    h: np.ndarray, a: np.ndarray, x: np.ndarray, y: np.ndarray, w: np.ndarray, n: int
) -> np.ndarray:
    """Parameters: [att(n), def(n), mu, home, rho]."""

    def nll(p: np.ndarray) -> tuple[float, np.ndarray]:
        att, dfn, mu, home, rho = p[:n], p[n : 2 * n], p[2 * n], p[2 * n + 1], p[2 * n + 2]
        lam = np.exp(mu + home + att[h] - dfn[a])
        nu = np.exp(mu + att[a] - dfn[h])
        tau = np.ones_like(lam)
        d_lam = np.zeros_like(lam)  # d log tau / d lam
        d_nu = np.zeros_like(lam)
        d_rho = np.zeros_like(lam)
        m00, m01, m10, m11 = (
            (x == 0) & (y == 0),
            (x == 0) & (y == 1),
            (x == 1) & (y == 0),
            (x == 1) & (y == 1),
        )
        tau[m00] = 1 - lam[m00] * nu[m00] * rho
        tau[m01] = 1 + lam[m01] * rho
        tau[m10] = 1 + nu[m10] * rho
        tau[m11] = 1 - rho
        tau = np.maximum(tau, 1e-10)
        d_lam[m00], d_nu[m00] = -nu[m00] * rho / tau[m00], -lam[m00] * rho / tau[m00]
        d_rho[m00] = -lam[m00] * nu[m00] / tau[m00]
        d_lam[m01], d_rho[m01] = rho / tau[m01], lam[m01] / tau[m01]
        d_nu[m10], d_rho[m10] = rho / tau[m10], nu[m10] / tau[m10]
        d_rho[m11] = -1 / tau[m11]

        ll = w * (x * np.log(lam) - lam + y * np.log(nu) - nu + np.log(tau))
        g_eta_h = w * (x - lam + lam * d_lam)  # d ll / d log lam
        g_eta_a = w * (y - nu + nu * d_nu)
        grad = np.zeros_like(p)
        np.add.at(grad, h, g_eta_h)  # att[h]
        np.add.at(grad, a, g_eta_a)  # att[a]
        np.add.at(grad, n + a, -g_eta_h)  # def[a]
        np.add.at(grad, n + h, -g_eta_a)  # def[h]
        grad[2 * n] = g_eta_h.sum() + g_eta_a.sum()
        grad[2 * n + 1] = g_eta_h.sum()
        grad[2 * n + 2] = (w * d_rho).sum()
        scale = w.sum()
        pen = CENTRE_PENALTY * scale * (att.mean() ** 2 + dfn.mean() ** 2)
        grad = -grad
        grad[:n] += CENTRE_PENALTY * scale * 2 * att.mean() / n
        grad[n : 2 * n] += CENTRE_PENALTY * scale * 2 * dfn.mean() / n
        return float(-ll.sum() + pen) / scale, grad / scale

    start = np.zeros(2 * n + 3)
    start[2 * n] = np.log(max((x.mean() + y.mean()) / 2, 0.1))
    bounds = [(None, None)] * (2 * n + 2) + [RHO_BOUNDS]
    res = minimize(nll, start, jac=True, method="L-BFGS-B", bounds=bounds, options={"maxiter": 2000})
    return np.asarray(res.x)


class DixonColes:
    name = "dixon_coles"
    refit_in_season = True  # no as-of inputs: walk-forward refits it through the test season

    def __init__(self, xi: float = XI) -> None:
        self.xi = xi

    def fit(self, train: pd.DataFrame) -> None:
        self.attack: dict[int, dict[int, float]] = {}
        self.defence: dict[int, dict[int, float]] = {}
        self.league: dict[int, tuple[float, float, float]] = {}  # mu, home, rho
        for lg, d in train.groupby("league_id"):
            teams = sorted(set(d.home_team_id) | set(d.away_team_id))
            idx = {t: i for i, t in enumerate(teams)}
            n = len(teams)
            days = (d.kickoff_utc.max() - d.kickoff_utc).dt.total_seconds().to_numpy() / 86400.0
            p = _fit_league(
                d.home_team_id.map(idx).to_numpy(),
                d.away_team_id.map(idx).to_numpy(),
                d.ft_home.to_numpy(float),
                d.ft_away.to_numpy(float),
                np.exp(-self.xi * days),
                n,
            )
            self.attack[int(lg)] = {int(t): float(p[i]) for t, i in idx.items()}
            self.defence[int(lg)] = {int(t): float(p[n + i]) for t, i in idx.items()}
            self.league[int(lg)] = (float(p[2 * n]), float(p[2 * n + 1]), float(p[2 * n + 2]))

    def rates(self, test: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        lam_h, lam_a, rho = np.empty(len(test)), np.empty(len(test)), np.empty(len(test))
        cols = zip(test.league_id, test.home_team_id, test.away_team_id, strict=True)
        for i, (lg, h, a) in enumerate(cols):
            mu, home, r = self.league.get(int(lg), (0.25, 0.2, 0.0))
            att, dfn = self.attack.get(int(lg), {}), self.defence.get(int(lg), {})
            lam_h[i] = np.exp(mu + home + att.get(int(h), 0.0) - dfn.get(int(a), 0.0))
            lam_a[i] = np.exp(mu + att.get(int(a), 0.0) - dfn.get(int(h), 0.0))
            rho[i] = r
        return lam_h, lam_a, rho

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        lam_h, lam_a, rho = self.rates(test)
        if len(test) == 0:
            return np.zeros((0, 11, 11))
        return np.concatenate(
            [grids_from_rates(lam_h[i : i + 1], lam_a[i : i + 1], float(rho[i])) for i in range(len(test))]
        )
