"""A messy small world, synced once into the throwaway database, for the ingest and quality tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from pitchedge.collect import ApiClient, DbCheckpoint, DbSink, sync
from pitchedge.db.engine import get_engine, reset
from pitchedge.provider import create_app
from pitchedge.world import World, simulate
from pitchedge.world.params import DEFAULT_PARAMS

MESSY = replace(
    DEFAULT_PARAMS,
    dup_fixture_rate=0.08,
    float_id_rate=0.1,
    correction_rate=0.5,
    postponed_rate=0.04,
    cancelled_rate=0.03,
    alias_rate=0.25,
    stray_sport_rate=0.02,
    local_date_only_rate=0.1,
)


def messy_world(seed: int = 11) -> World:
    return simulate(seed=seed, small=True, params=MESSY)


def collect(engine: Engine, world: World) -> None:
    with TestClient(create_app(world), base_url="http://provider") as http:
        api = ApiClient("http://provider", client=http, max_rps=1e6)
        sync(api, DbSink(engine), DbCheckpoint(engine), competitions=[1, 3])


@pytest.fixture(scope="module")
def loaded(db_url: str) -> tuple[Engine, World, Callable[[], None]]:
    """Reset, then collect at 'now', advance one round, collect, advance again, collect."""
    from pitchedge.ingest import ingest

    reset(db_url)
    engine = get_engine(db_url)
    world = messy_world()
    collect(engine, world)
    for _ in range(2):
        world.advance(1)
        collect(engine, world)
    ingest(engine)
    return engine, world, lambda: ingest(engine)
