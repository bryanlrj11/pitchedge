from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pitchedge.collect import ApiClient, DbCheckpoint, DbSink, sync
from pitchedge.db.engine import get_engine
from pitchedge.db.tables import raw_pull
from pitchedge.provider import create_app
from pitchedge.world import simulate

pytestmark = pytest.mark.integration


def test_sync_into_postgres(fresh_db: str) -> None:
    engine = get_engine(fresh_db)
    world = simulate(seed=7, small=True)
    api = ApiClient(
        "http://provider", client=TestClient(create_app(world), base_url="http://provider"), max_rps=1e6
    )
    report = sync(api, DbSink(engine), DbCheckpoint(engine), competitions=[2])
    with engine.connect() as conn:
        n = conn.execute(select(func.count()).select_from(raw_pull)).scalar_one()
    assert n == report.requests
    state = DbCheckpoint(engine).load()
    assert state["high_water"]["2"] and not state["pending"]


def test_collect_run_logs_only_its_own_counts(fresh_db: str) -> None:
    """A client reused across runs keeps running totals; each collect run logs its own share."""
    from pitchedge.db.tables import pipeline_run
    from pitchedge.pipeline import collect_once

    engine = get_engine(fresh_db)
    world = simulate(seed=7, small=True)
    with TestClient(create_app(world), base_url="http://provider") as http:
        api = ApiClient("http://provider", client=http, max_rps=1e6)
        api.stats.retries, api.stats.errors, api.stats.rate_limited = (
            50,
            7,
            3,
        )  # as if an earlier run had them
        collect_once(engine, api)
    with engine.connect() as conn:
        detail = conn.execute(
            select(pipeline_run.c.detail).where(pipeline_run.c.stage == "collect")
        ).scalar_one()
    assert (detail["retries"], detail["errors"], detail["rate_limited"]) == (0, 0, 0)
