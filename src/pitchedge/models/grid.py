"""The grid contract: an 11x11 matrix of scoreline probabilities (0-10 goals each side) that sums to 1."""

from __future__ import annotations

from typing import Protocol

import numpy as np
import pandas as pd

from pitchedge.markets.grid import GRID_SIZE, Grid, poisson_grid

__all__ = ["GRID_SIZE", "GridModel", "assert_grid", "floor_grid", "grids_from_rates"]


def assert_grid(grid: Grid) -> None:
    if grid.shape != (GRID_SIZE, GRID_SIZE):
        raise ValueError(f"grid shape {grid.shape}, expected {(GRID_SIZE, GRID_SIZE)}")
    if not np.all(np.isfinite(grid)) or grid.min() < 0:
        raise ValueError("grid has negative or non-finite cells")
    if abs(float(grid.sum()) - 1.0) > 1e-6:
        raise ValueError(f"grid sums to {grid.sum():.8f}")


def floor_grid(grid: Grid, eps: float = 1e-9) -> Grid:
    """Floor every cell at eps and renormalise, so log loss is always finite."""
    g = np.maximum(np.asarray(grid, dtype=np.float64), eps)
    out: Grid = g / g.sum(axis=(-2, -1), keepdims=True)
    return out


class GridModel(Protocol):
    name: str

    def fit(self, train: pd.DataFrame) -> None: ...
    def predict(self, test: pd.DataFrame) -> np.ndarray: ...


def grids_from_rates(lam_h: np.ndarray, lam_a: np.ndarray, rho: float = 0.0) -> np.ndarray:
    """Stack of floored Poisson/Dixon-Coles grids, one per (home rate, away rate) pair."""
    lam_h = np.clip(lam_h, 0.05, 8.0)
    lam_a = np.clip(lam_a, 0.05, 8.0)
    if len(lam_h) == 0:
        return np.zeros((0, 11, 11))
    return floor_grid(np.stack([poisson_grid(h, a, rho) for h, a in zip(lam_h, lam_a, strict=True)]))
