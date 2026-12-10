"""Scoreline grids and the market prices derived from them.

A grid is an 11x11 array: `grid[h, a]` = P(home scores h, away scores a), for 0..10 goals each.
Every market price in the project comes from a grid, so all markets stay consistent with each other.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.stats import poisson

GRID_SIZE = 11
Grid = NDArray[np.float64]


def poisson_grid(lam_home: float, lam_away: float, rho: float = 0.0, size: int = GRID_SIZE) -> Grid:
    """Independent Poisson grid with the Dixon-Coles low-score correction `rho`, renormalised."""
    goals = np.arange(size)
    grid = np.outer(poisson.pmf(goals, lam_home), poisson.pmf(goals, lam_away))
    if rho:
        grid[0, 0] *= 1 - lam_home * lam_away * rho
        grid[0, 1] *= 1 + lam_home * rho
        grid[1, 0] *= 1 + lam_away * rho
        grid[1, 1] *= 1 - rho
    grid = np.clip(grid, 0.0, None)
    return np.asarray(grid / grid.sum(), dtype=np.float64)


def one_x_two(grid: Grid) -> tuple[float, float, float]:
    """(home win, draw, away win)."""
    return float(np.tril(grid, -1).sum()), float(np.trace(grid)), float(np.triu(grid, 1).sum())


def _totals(grid: Grid) -> Grid:
    size = grid.shape[0]
    idx = np.add.outer(np.arange(size), np.arange(size))
    return np.asarray(
        np.bincount(idx.ravel(), weights=grid.ravel(), minlength=2 * size - 1), dtype=np.float64
    )


def over_under(grid: Grid, line: float = 2.5) -> tuple[float, float]:
    """(over, under) for a half-goal line."""
    totals = _totals(grid)
    over = float(totals[int(np.floor(line)) + 1 :].sum())
    return over, 1.0 - over


def btts(grid: Grid) -> tuple[float, float]:
    """(both teams score, not both)."""
    yes = float(grid[1:, 1:].sum())
    return yes, 1.0 - yes


def asian_half(grid: Grid, line: float) -> tuple[float, float]:
    """Asian handicap on a half line for the home side, e.g. -0.5 or +0.5: (home covers, away covers)."""
    if line * 2 % 2 != 1:
        raise ValueError("only half lines (..., -0.5, +0.5, ...) have no push")
    size = grid.shape[0]
    margin = np.subtract.outer(np.arange(size), np.arange(size))  # home - away
    home = float(grid[margin + line > 0].sum())
    return home, 1.0 - home
