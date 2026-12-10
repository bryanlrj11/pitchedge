"""Does a model know something the closing price does not?

Offset multinomial logit: the closing price's log-probabilities are the offset, the model's log-ratios
(home vs draw, away vs draw, each minus the close's) are the inputs. It is fitted on all other seasons and
scored on the held-out one, so every row is out of fold. delta_ll = log loss with the model's help minus
log loss of the close alone; negative means the model added information. "ADDS INFO" needs the mean change
below zero and its z-score at or below -2; anything else is "NO SIGNAL".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

Z_THRESHOLD = -2.0
RIDGE = 1e-3


@dataclass(frozen=True)
class ResidualResult:
    delta_ll: float
    z: float
    n: int
    verdict: str


def _inputs(close: np.ndarray, model: np.ndarray) -> np.ndarray:
    lc, lm = np.log(np.clip(close, 1e-12, 1)), np.log(np.clip(model, 1e-12, 1))
    return np.column_stack(
        [(lm[:, 0] - lm[:, 1]) - (lc[:, 0] - lc[:, 1]), (lm[:, 2] - lm[:, 1]) - (lc[:, 2] - lc[:, 1])]
    )


def _logits(w: np.ndarray, offset: np.ndarray, x: np.ndarray) -> np.ndarray:
    adj = np.zeros_like(offset)
    adj[:, 0] = w[0] + x @ w[1:3]
    adj[:, 2] = w[3] + x @ w[4:6]
    out: np.ndarray = offset + adj
    return out


def _row_nll(w: np.ndarray, offset: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    z = _logits(w, offset, x)
    out: np.ndarray = np.logaddexp.reduce(z, axis=1) - z[np.arange(len(y)), y]
    return out


def _fit(offset: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    onehot = np.eye(3)[y]

    def obj(w: np.ndarray) -> tuple[float, np.ndarray]:
        z = _logits(w, offset, x)
        p = np.exp(z - np.logaddexp.reduce(z, axis=1, keepdims=True))
        r = p - onehot
        g = np.concatenate([[r[:, 0].sum()], x.T @ r[:, 0], [r[:, 2].sum()], x.T @ r[:, 2]])
        n = len(y)
        loss = float(_row_nll(w, offset, x, y).sum()) / n + RIDGE * float(w @ w)
        return loss, g / n + 2 * RIDGE * w

    return np.asarray(minimize(obj, np.zeros(6), jac=True, method="L-BFGS-B").x)


def residual_test(
    close_probs: np.ndarray, model_probs: np.ndarray, outcome: np.ndarray, fold: np.ndarray
) -> ResidualResult:
    close = np.asarray(close_probs, dtype=float)
    close = close / close.sum(axis=1, keepdims=True)
    offset = np.log(np.clip(close, 1e-12, 1))
    x = _inputs(close, np.asarray(model_probs, dtype=float))
    y = np.asarray(outcome, dtype=int)
    fold = np.asarray(fold)
    delta = np.empty(len(y))
    for f in np.unique(fold):
        held = fold == f
        if held.all():
            raise ValueError("residual test needs at least two folds")
        w = _fit(offset[~held], x[~held], y[~held])
        delta[held] = _row_nll(w, offset[held], x[held], y[held]) - _row_nll(
            np.zeros(6), offset[held], x[held], y[held]
        )
    mean = float(delta.mean())
    se = float(delta.std(ddof=1) / np.sqrt(len(delta))) if len(delta) > 1 else float("inf")
    z = mean / se if se > 0 else 0.0
    verdict = "ADDS INFO" if mean < 0 and z <= Z_THRESHOLD else "NO SIGNAL"
    return ResidualResult(mean, z, len(delta), verdict)
