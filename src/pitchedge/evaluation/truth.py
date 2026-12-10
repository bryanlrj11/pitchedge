"""Distance from the truth, which only a made-up world can offer."""

from __future__ import annotations

import numpy as np


def mean_kl(p_true: np.ndarray, p_model: np.ndarray) -> float:
    """Mean KL(true || model) over rows, in nats."""
    t = np.clip(np.asarray(p_true, dtype=float), 1e-12, 1)
    m = np.clip(np.asarray(p_model, dtype=float), 1e-12, 1)
    return float((t * np.log(t / m)).sum(axis=1).mean())
