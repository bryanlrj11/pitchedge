from __future__ import annotations

import pytest

from pitchedge.markets.devig import implied, multiplicative, overround, shin
from pitchedge.markets.grid import asian_half, btts, one_x_two, over_under, poisson_grid

ODDS = [1.40, 4.60, 8.50]


def test_multiplicative_sums_to_one() -> None:
    assert sum(multiplicative(ODDS)) == pytest.approx(1.0)
    assert overround(ODDS) == pytest.approx(sum(implied(ODDS)))


def test_shin_sums_to_one_and_reduces_favourite_longshot() -> None:
    p, z = shin(ODDS)
    m = multiplicative(ODDS)
    assert sum(p) == pytest.approx(1.0, abs=1e-9)
    assert 0 < z < 0.2
    assert p[0] > m[0] and p[2] < m[2]  # Shin moves margin off the favourite onto the longshot
    fair = [2.0, 4.0, 4.0]  # no margin -> unchanged
    assert shin(fair)[0] == pytest.approx([0.5, 0.25, 0.25])


def test_grid_markets_consistent() -> None:
    g = poisson_grid(1.6, 1.1, rho=-0.08)
    h, d, a = one_x_two(g)
    assert h + d + a == pytest.approx(1.0)
    assert sum(over_under(g, 2.5)) == pytest.approx(1.0)
    assert sum(btts(g)) == pytest.approx(1.0)
    assert asian_half(g, -0.5)[0] == pytest.approx(h)
