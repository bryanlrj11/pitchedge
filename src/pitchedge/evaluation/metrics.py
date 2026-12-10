"""Per-row scoring rules. Outcomes: 0 home win, 1 draw, 2 away win. Lower is better for all of them."""

from __future__ import annotations

import numpy as np

EPS = 1e-12


def rps(probs: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Ranked probability score for ordered H/D/A: half the summed squared gaps of the cumulative probs."""
    probs = np.asarray(probs, dtype=float)
    obs = np.eye(3)[np.asarray(outcome, dtype=int)]
    gap = np.cumsum(probs, axis=1)[:, :2] - np.cumsum(obs, axis=1)[:, :2]
    out: np.ndarray = (gap**2).sum(axis=1) / 2.0
    return out


def log_loss(probs: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    p = np.asarray(probs, dtype=float)[np.arange(len(outcome)), np.asarray(outcome, dtype=int)]
    out: np.ndarray = -np.log(np.maximum(p, EPS))
    return out


def binary_log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    y = np.asarray(y, dtype=float)
    out: np.ndarray = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    return out


def exact_score_ll(grids: np.ndarray, hg: np.ndarray, ag: np.ndarray) -> np.ndarray:
    """-log P(exact score); scores above 10 count in the last row/column of the grid."""
    size = grids.shape[-1]
    h = np.minimum(np.asarray(hg, dtype=int), size - 1)
    a = np.minimum(np.asarray(ag, dtype=int), size - 1)
    out: np.ndarray = -np.log(np.maximum(grids[np.arange(len(h)), h, a], EPS))
    return out
