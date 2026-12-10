"""HTTP client for the provider: rate limit, retries with exponential backoff and jitter, block detection.

It never tries to get around a block: after `max_403` refusals in a row it stops and raises.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np


class ProviderError(RuntimeError):
    """The provider kept failing after every retry."""


class ProviderBlocked(ProviderError):
    """The provider refused us repeatedly (403). Stop and let a person look."""


@dataclass
class CollectorStats:
    requests: int = 0
    retries: int = 0
    rate_limited: int = 0
    errors: int = 0
    blocked: int = 0


@dataclass(frozen=True)
class RawResponse:
    endpoint: str
    params: dict[str, Any]
    status: int
    payload: Any
    received_at: datetime


@dataclass
class ApiClient:
    base_url: str
    client: httpx.Client | None = None
    max_rps: float = 20.0
    max_retries: int = 5
    backoff_base_s: float = 0.2
    max_403: int = 3
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    seed: int = 0
    stats: CollectorStats = field(default_factory=CollectorStats)

    def __post_init__(self) -> None:
        self._http = self.client or httpx.Client(base_url=self.base_url, timeout=30.0)
        self._rng = np.random.default_rng(self.seed)
        self._next_slot = 0.0

    def _throttle(self) -> None:
        now = self.clock()
        if now < self._next_slot:
            self.sleep(self._next_slot - now)
            now = self._next_slot
        self._next_slot = now + 1.0 / self.max_rps

    def _backoff(self, attempt: int) -> float:
        return float(self.backoff_base_s * 2**attempt * self._rng.uniform(0.5, 1.5))

    def get(self, path: str, params: dict[str, Any] | None = None) -> RawResponse:
        """GET with retries. 2xx and 404 are returned; 429/5xx are retried; repeated 403 raises."""
        params = params or {}
        attempt, refusals = 0, 0
        while True:
            self._throttle()
            self.stats.requests += 1
            try:
                r = self._http.get(path, params=params)
            except httpx.TransportError as exc:
                status, r_opt = 599, None
                if attempt >= self.max_retries:
                    raise ProviderError(f"{path}: {exc}") from exc
            else:
                status, r_opt = r.status_code, r
            if r_opt is not None and (status < 400 or status == 404):
                return RawResponse(
                    endpoint=path,
                    params=params,
                    status=status,
                    payload=r_opt.json() if status < 400 else None,
                    received_at=_sim_time(r_opt),
                )
            if status == 403:
                refusals += 1
                self.stats.blocked += 1
                if refusals >= self.max_403:
                    raise ProviderBlocked(f"{path}: refused {refusals} times in a row; stopping")
                self.sleep(self._backoff(refusals))
                continue
            if attempt >= self.max_retries:
                raise ProviderError(f"{path}: gave up after {attempt} retries (last status {status})")
            self.stats.retries += 1
            if status == 429 and r_opt is not None:
                self.stats.rate_limited += 1
                wait = float(r_opt.headers.get("Retry-After", 0) or 0) or self._backoff(attempt)
            else:
                self.stats.errors += 1
                wait = self._backoff(attempt)
            self.sleep(wait)
            attempt += 1


def _sim_time(r: httpx.Response) -> datetime:
    """When the source says it served this response (its simulated clock), else the wall clock."""
    stamp = r.headers.get("X-Sim-Time")
    return datetime.fromtimestamp(int(stamp), UTC) if stamp else datetime.now(UTC)
