"""Collector behaviour against the in-process fake provider: retries, backoff, blocks, resume, increments."""

from __future__ import annotations

from collections import Counter

import pytest
from fastapi.testclient import TestClient

from pitchedge.collect import ApiClient, MemoryCheckpoint, MemorySink, ProviderBlocked, ProviderError, sync
from pitchedge.collect.client import RawResponse
from pitchedge.provider import FaultConfig, create_app
from pitchedge.world import World, simulate


class FakeTime:
    def __init__(self) -> None:
        self.t = 0.0
        self.waits: list[float] = []

    def sleep(self, s: float) -> None:
        self.waits.append(s)
        self.t += s

    def clock(self) -> float:
        return self.t


def _api(world: World, faults: FaultConfig | None = None, **kw: object) -> tuple[ApiClient, FakeTime]:
    ft = FakeTime()
    http = TestClient(create_app(world, faults), base_url="http://provider")
    opts: dict[str, object] = {"max_rps": 1000.0, "sleep": ft.sleep, "clock": ft.clock} | kw
    return ApiClient("http://provider", client=http, **opts), ft  # type: ignore[arg-type]


@pytest.fixture()
def world() -> World:
    return simulate(seed=7, small=True)


def test_retries_on_5xx_then_succeeds(world: World) -> None:
    api, _ = _api(world, FaultConfig(error_rate=0.3, seed=1))
    for _ in range(10):
        assert api.get("/v1/competitions").status == 200
    assert api.stats.retries > 0 and api.stats.errors == api.stats.retries


def test_backoff_grows_with_jitter_band(world: World) -> None:
    api, ft = _api(world, FaultConfig(error_rate=1.0), max_retries=3, backoff_base_s=0.2)
    with pytest.raises(ProviderError):
        api.get("/v1/competitions")
    assert len(ft.waits) == 3
    for k, w in enumerate(ft.waits):
        assert 0.2 * 2**k * 0.5 <= w <= 0.2 * 2**k * 1.5


def test_honours_retry_after(world: World) -> None:
    api, ft = _api(world, FaultConfig(rate_limit_every=2, retry_after_s=1.5))
    api.get("/v1/competitions")
    assert api.get("/v1/competitions").status == 200
    assert 1.5 in ft.waits and api.stats.rate_limited == 1


def test_repeated_403_stops(world: World) -> None:
    api, _ = _api(world, FaultConfig(block_after=1), max_403=3)
    api.get("/v1/competitions")
    with pytest.raises(ProviderBlocked):
        api.get("/v1/competitions")
    assert api.stats.blocked == 3


def test_404_is_recorded_not_raised(world: World) -> None:
    api, _ = _api(world)
    r = api.get("/v1/fixtures/1")
    assert r.status == 404 and r.payload is None


def test_received_at_is_provider_clock(world: World) -> None:
    api, _ = _api(world)
    assert api.get("/v1/competitions").received_at == world.now_dt


def test_rate_limiter_caps_rps(world: World) -> None:
    api, ft = _api(world, max_rps=5.0)
    for _ in range(11):
        api.get("/v1/competitions")
    assert ft.t >= 2.0 - 1e-9


def _detail_ids(sink: MemorySink) -> list[int]:
    return [
        int(r.endpoint.rsplit("/", 1)[1])
        for r in sink.rows
        if r.endpoint.count("/") == 3 and r.endpoint.startswith("/v1/fixtures/")
    ]


class CrashingSink(MemorySink):
    def __init__(self, crash_after: int) -> None:
        super().__init__()
        self.crash_after = crash_after

    def write(self, resp: RawResponse) -> None:
        if len(_detail_ids(self)) >= self.crash_after and resp.endpoint.startswith("/v1/fixtures/"):
            raise RuntimeError("simulated crash")
        super().write(resp)


def test_resume_from_checkpoint(world: World) -> None:
    cp = MemoryCheckpoint()
    first = CrashingSink(crash_after=40)
    with pytest.raises(RuntimeError):
        sync(_api(world)[0], first, cp, competitions=[1])
    assert cp.load()["pending"]
    second = MemorySink()
    report = sync(_api(world)[0], second, cp, competitions=[1])
    seen = Counter(_detail_ids(first) + _detail_ids(second))
    assert set(seen) == set(report.listed_ids)
    assert max(seen.values()) <= 2  # only the fixture in flight at the crash is fetched twice
    assert sum(v == 2 for v in seen.values()) <= 1
    assert not cp.load()["pending"]


def test_incremental_sync_fetches_only_changes(world: World) -> None:
    cp = MemoryCheckpoint()
    first = sync(_api(world)[0], MemorySink(), cp, competitions=[1])
    world.advance(1)
    sink = MemorySink()
    second = sync(_api(world)[0], sink, cp, competitions=[1])
    assert 0 < len(second.listed_ids) < len(first.listed_ids) / 5
    round11 = {m.fixture_id for m in world.fixtures if m.league_id == 1 and (m.season, m.round) == (4, 11)}
    assert round11 <= set(second.listed_ids)
