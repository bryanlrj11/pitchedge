"""Paired bootstrap: confidence interval for the mean of a - b over the same matches."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CI:
    mean: float
    lo: float
    hi: float


def paired_ci(
    a: np.ndarray,
    b: np.ndarray,
    n_boot: int = 2000,
    seed: int = 0,
    level: float = 0.95,
    chunk: int = 100,
) -> CI:
    """Resample indices `chunk` rows at a time, so memory stays near chunk x n, not n_boot x n.

    The generator yields the same index stream whatever the chunk size, so the interval does not change.
    """
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    for start in range(0, n_boot, chunk):
        k = min(chunk, n_boot - start)
        means[start : start + k] = diff[rng.integers(0, len(diff), size=(k, len(diff)))].mean(axis=1)
    tail = (1 - level) / 2 * 100
    lo, hi = np.percentile(means, [tail, 100 - tail])
    return CI(float(diff.mean()), float(lo), float(hi))
