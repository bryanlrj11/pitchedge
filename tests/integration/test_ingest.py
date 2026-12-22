from __future__ import annotations

import hashlib
from collections.abc import Callable

import pytest
from sqlalchemy import Engine, func, select, text, update

from pitchedge.db.tables import match, match_history, match_source_id, raw_pull
from pitchedge.world import World
from pitchedge.world.feed import FULL_TIME

pytestmark = pytest.mark.integration
Loaded = tuple[Engine, World, Callable[[], None]]
CORE = (
    "league",
    "team",
    "team_alias",
    "player",
    "match",
    "match_history",
    "match_source_id",
    "lineup",
    "match_event",
    "team_match_stats",
    "odds_snapshot",
)


def _match_for(engine: Engine, source_id: int) -> int | None:
    with engine.connect() as conn:
        return conn.execute(
            select(match_source_id.c.match_id).where(match_source_id.c.source_id == source_id)
        ).scalar_one_or_none()


def _core_hash(engine: Engine) -> dict[str, str]:
    out = {}
    with engine.connect() as conn:
        for t in CORE:
            rows = conn.execute(text(f"select * from core.{t} order by 1, 2")).fetchall()
            out[t] = hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()
    return out


def test_every_clean_fixture_lands(loaded: Loaded) -> None:
    engine, world, _ = loaded
    wanted = [m for m in world.fixtures if m.league_id in (1, 3) and not m.mess.alias]
    missing = [m.fixture_id for m in wanted if _match_for(engine, m.fixture_id) is None]
    assert not missing


def test_duplicate_ids_map_to_one_match(loaded: Loaded) -> None:
    engine, world, _ = loaded
    dups = [m for m in world.fixtures if m.league_id in (1, 3) and m.mess.dup_id and not m.mess.alias]
    assert dups
    for m in dups:
        assert m.mess.dup_id is not None
        assert _match_for(engine, m.fixture_id) == _match_for(engine, m.mess.dup_id) is not None


def test_one_core_match_per_true_fixture(loaded: Loaded) -> None:
    engine, world, _ = loaded
    n_true = sum(1 for m in world.fixtures if m.league_id in (1, 3))
    with engine.connect() as conn:
        n_core = conn.execute(select(func.count()).select_from(match)).scalar_one()
        n_review = conn.execute(
            text("select count(*) from ops.name_review where resolved_team_id is null")
        ).scalar_one()
    assert n_core <= n_true and n_core >= n_true - 10 * n_review


def test_scores_match_truth_after_corrections(loaded: Loaded) -> None:
    engine, world, _ = loaded
    with engine.connect() as conn:
        for m in world.fixtures:
            if m.league_id not in (1, 3) or (m.season, m.round) > (world.now.season, world.now.round - 1):
                continue
            mid = _match_for(engine, m.fixture_id)
            if mid is None or m.ft is None or m.mess.cancelled:
                continue
            if m.kickoff_utc + FULL_TIME > world.now_dt:  # postponed into the future: not played yet
                continue
            row = conn.execute(
                select(match.c.ft_home, match.c.ft_away, match.c.status).where(match.c.match_id == mid)
            ).one()
            assert (row.ft_home, row.ft_away) == m.ft, m.fixture_id


def test_correction_latest_wins_history_kept(loaded: Loaded) -> None:
    engine, world, _ = loaded
    seen = [
        m
        for m in world.fixtures
        if m.league_id in (1, 3) and (m.season, m.round) == (4, 11) and m.mess.correction and not m.mess.alias
    ]
    assert seen, "messy world should have corrections in round 11"
    with engine.connect() as conn:
        for m in seen:
            mid = _match_for(engine, m.fixture_id)
            finals = conn.execute(
                select(match_history.c.ft_home, match_history.c.ft_away)
                .where(match_history.c.match_id == mid, match_history.c.status == "finished")
                .order_by(match_history.c.provider_updated_at)
            ).fetchall()
            assert [tuple(r) for r in finals] == [m.mess.correction, m.ft]


def test_postponed_then_rescheduled(loaded: Loaded) -> None:
    engine, world, _ = loaded
    moved = [
        m
        for m in world.fixtures
        if m.league_id in (1, 3) and m.mess.postponed and not m.mess.alias and m.kickoff_utc < world.now_dt
    ]
    assert moved
    with engine.connect() as conn:
        for m in moved:
            row = conn.execute(
                select(match.c.kickoff_utc, match.c.status).where(
                    match.c.match_id == _match_for(engine, m.fixture_id)
                )
            ).one()
            assert row.kickoff_utc == m.kickoff_utc


def test_stray_sport_skipped(loaded: Loaded) -> None:
    engine, world, _ = loaded
    assert any(r["competition_id"] in (1, 3) for r in world.stray)
    with engine.connect() as conn:
        n = conn.execute(
            select(func.count())
            .select_from(match_source_id)
            .where(match_source_id.c.source_id >= 800_000, match_source_id.c.source_id < 900_000)
        ).scalar_one()
    assert n == 0


def test_unresolvable_names_go_to_review(loaded: Loaded) -> None:
    engine, world, _ = loaded
    typos = [
        m for m in world.fixtures if m.league_id in (1, 3) and m.mess.alias and m.mess.alias[1] == "typo"
    ]
    assert typos
    with engine.connect() as conn:
        n = conn.execute(
            text("select count(*) from ops.name_review where resolved_team_id is null")
        ).scalar_one()
    assert n >= 1


def test_ingest_idempotent(loaded: Loaded) -> None:
    engine, _, rerun = loaded
    before = _core_hash(engine)
    with engine.begin() as conn:
        conn.execute(update(raw_pull).values(processed_at=None))
    rerun()
    assert _core_hash(engine) == before


def test_natural_key_uses_utc_date(loaded: Loaded) -> None:
    """League 3 is UTC-3: a 21:30 local kick-off is the next day in UTC; the key uses the UTC date."""
    engine, _, _ = loaded
    with engine.connect() as conn:
        wrong = conn.execute(
            text(
                "select count(*) from core.match"
                " where kickoff_date_utc <> (kickoff_utc at time zone 'UTC')::date"
            )
        ).scalar_one()
        crosses = conn.execute(
            text(
                "select count(*) from core.match where league_id = 3 and kickoff_date_utc <>"
                " ((kickoff_utc at time zone 'UTC') - interval '3 hours')::date"
            )
        ).scalar_one()
    assert wrong == 0
    assert crosses > 0, "test world should have local kick-offs that cross midnight"


def test_run_log_records_status(loaded: Loaded) -> None:
    from pitchedge.ops.run_log import track

    engine, _, _ = loaded
    with track(engine, "demo-ok") as h:
        h.rows_in, h.rows_out = 3, 2
    with pytest.raises(ValueError), track(engine, "demo-fail"):
        raise ValueError("boom")
    with engine.connect() as conn:
        rows = dict(
            conn.execute(
                text(
                    "select stage, status from ops.pipeline_run"
                    " where stage like 'demo-%' and ended_at is not null"
                )
            )
            .tuples()
            .all()
        )
    assert rows == {"demo-ok": "ok", "demo-fail": "failed"}
