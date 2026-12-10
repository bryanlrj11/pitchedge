from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import Engine, select, update

from pitchedge.db.tables import odds_snapshot, pipeline_run, quality_result
from pitchedge.quality import QualityError, enforce, run_all
from pitchedge.world import World

pytestmark = pytest.mark.integration
Loaded = tuple[Engine, World, Callable[[], None]]


def test_quality_clean_world_passes(loaded: Loaded) -> None:
    engine, _, _ = loaded
    results = run_all(engine)
    assert {r.name for r in results} >= {
        "natural_key_unique",
        "two_different_teams",
        "scores_only_when_finished",
        "odds_above_one",
        "overround_in_band",
        "close_before_kickoff",
        "unresolved_names",
        "round_sizes",
        "freshness",
    }
    failed = [r for r in results if r.severity == "error" and not r.passed]
    assert not failed, failed
    enforce(results)
    with engine.connect() as conn:
        assert conn.execute(select(quality_result.c.check_name)).fetchall()


def test_quality_catches_bad_odds(loaded: Loaded, db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    engine, _, _ = loaded
    with engine.begin() as conn:
        key = conn.execute(
            select(odds_snapshot.c.match_id, odds_snapshot.c.market, odds_snapshot.c.phase).limit(1)
        ).one()
        old = conn.execute(
            select(odds_snapshot.c.price_1).where(
                odds_snapshot.c.match_id == key.match_id,
                odds_snapshot.c.market == key.market,
                odds_snapshot.c.phase == key.phase,
            )
        ).scalar_one()
        where = (
            (odds_snapshot.c.match_id == key.match_id)
            & (odds_snapshot.c.market == key.market)
            & (odds_snapshot.c.phase == key.phase)
        )
        conn.execute(update(odds_snapshot).where(where).values(price_1=0.9))
    try:
        results = run_all(engine)
        bad = next(r for r in results if r.name == "odds_above_one")
        assert not bad.passed
        with pytest.raises(QualityError):
            enforce(results)
        from pitchedge import cli

        monkeypatch.setenv("PITCHEDGE_DATABASE_URL", db_url)
        assert cli.main(["check"]) == 1
        with engine.connect() as conn:
            status = conn.execute(
                select(pipeline_run.c.status)
                .where(pipeline_run.c.stage == "check")
                .order_by(pipeline_run.c.run_id.desc())
                .limit(1)
            ).scalar_one()
        assert status == "failed"  # the Pipeline screen must not show a failed gate as ok
    finally:
        with engine.begin() as conn:
            conn.execute(update(odds_snapshot).where(where).values(price_1=old))
