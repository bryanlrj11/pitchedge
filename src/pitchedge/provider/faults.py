"""Fault injection: rate limits, blocks and server errors, like a real source on a bad day."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FaultConfig:
    rate_limit_every: int = 0  # every Nth request gets 429 (0 = never)
    retry_after_s: float = 0.0
    error_rate: float = 0.0  # share of requests that get a 503
    block_after: int | None = None  # every request after this many gets 403
    seed: int = 0


class FaultInjector:
    def __init__(self, cfg: FaultConfig) -> None:
        self.cfg = cfg
        self.count = 0
        self.rng = np.random.default_rng(cfg.seed)

    def check(self) -> tuple[int, dict[str, str]] | None:
        """Status code and headers to fail this request with, or None to serve it."""
        self.count += 1
        cfg = self.cfg
        if cfg.block_after is not None and self.count > cfg.block_after:
            return 403, {}
        if cfg.rate_limit_every and self.count % cfg.rate_limit_every == 0:
            return 429, {"Retry-After": f"{cfg.retry_after_s:g}"}
        if cfg.error_rate and self.rng.random() < cfg.error_rate:
            return 503, {}
        return None
