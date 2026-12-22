from __future__ import annotations

import numpy as np
import pytest

from pitchedge.evaluation.bootstrap import paired_ci
from pitchedge.evaluation.calibration import reliability, slope_intercept
from pitchedge.evaluation.metrics import binary_log_loss, exact_score_ll, log_loss, rps
from pitchedge.evaluation.truth import mean_kl
from pitchedge.markets.grid import poisson_grid


def test_rps_known_values() -> None:
    perfect = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    assert rps(perfect, np.array([0, 2])).tolist() == [0.0, 0.0]
    uniform = np.full((1, 3), 1 / 3)
    assert rps(uniform, np.array([0]))[0] == pytest.approx(5 / 18)
    assert rps(uniform, np.array([1]))[0] == pytest.approx(1 / 9)


def test_log_losses() -> None:
    p = np.array([[0.5, 0.3, 0.2]])
    assert log_loss(p, np.array([2]))[0] == pytest.approx(-np.log(0.2))
    assert binary_log_loss(np.array([0.8]), np.array([0]))[0] == pytest.approx(-np.log(0.2))
    g = poisson_grid(1.4, 1.1)[None]
    assert exact_score_ll(g, np.array([1]), np.array([12]))[0] == pytest.approx(-np.log(g[0, 1, 10]))


def test_bootstrap_ci_contains_true_mean() -> None:
    rng = np.random.default_rng(5)
    a, b = rng.normal(0.30, 0.1, 2000), rng.normal(0.29, 0.1, 2000)
    ci = paired_ci(a, b)
    assert ci.lo < 0.01 < ci.hi and ci.lo < ci.mean < ci.hi
    assert ci.mean == pytest.approx(float((a - b).mean()))


def test_slope_one_for_calibrated() -> None:
    rng = np.random.default_rng(1)
    p = rng.uniform(0.05, 0.95, 40_000)
    y = (rng.uniform(size=p.size) < p).astype(int)
    intercept, slope = slope_intercept(p, y)
    assert slope == pytest.approx(1.0, abs=0.05) and intercept == pytest.approx(0.0, abs=0.05)
    bins = reliability(p, y, bins=10)
    assert len(bins) == 10 and sum(b.n for b in bins) == p.size
    assert all(abs(b.mean_p - b.freq) < 0.03 for b in bins)


def test_mean_kl() -> None:
    p = np.array([[0.5, 0.3, 0.2]])
    assert mean_kl(p, p) == pytest.approx(0.0)
    assert mean_kl(p, np.array([[0.4, 0.3, 0.3]])) > 0


def test_bootstrap_chunking_keeps_the_same_draws() -> None:
    """Resamples are drawn in chunks (bounded memory); the interval must not depend on the chunk size."""
    rng = np.random.default_rng(9)
    a, b = rng.normal(0.30, 0.1, 500), rng.normal(0.29, 0.1, 500)
    one_go = paired_ci(a, b, n_boot=300, chunk=10_000)
    assert paired_ci(a, b, n_boot=300, chunk=7) == one_go
    assert paired_ci(a, b, n_boot=300) == one_go
