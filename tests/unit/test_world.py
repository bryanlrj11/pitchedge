"""The made-up world: determinism, realism, market behaviour, mess and the feed format."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from pitchedge.world import World, simulate
from pitchedge.world.clock import SimTime
from pitchedge.world.feed import fixture_record
from pitchedge.world.params import DEFAULT_PARAMS

BANNED_KEYS = {
    "startTimestamp",
    "homeTeam",
    "awayTeam",
    "homeScore",
    "awayScore",
    "tournament",
    "uniqueTournament",
    "statusCode",
    "customId",
    "slug",
    "winnerCode",
}


@pytest.fixture(scope="module")
def world() -> World:
    return simulate(seed=7)


@pytest.fixture(scope="module")
def small() -> World:
    return simulate(seed=7, small=True)


def _kl(p: np.ndarray, q: np.ndarray) -> float:
    return float(np.mean(np.sum(p * np.log(p / q), axis=1)))


def test_same_seed_same_world(small: World) -> None:
    again = simulate(seed=7, small=True)
    assert [(m.fixture_id, m.ft) for m in small.fixtures] == [(m.fixture_id, m.ft) for m in again.fixtures]


def test_different_seed_differs(small: World) -> None:
    other = simulate(seed=8, small=True)
    assert [m.ft for m in small.fixtures] != [m.ft for m in other.fixtures]


def test_sizes(world: World, small: World) -> None:
    assert len(world.leagues) == 3 and len(world.teams) == 60
    assert len(world.fixtures) == 3 * 380 * 6
    assert len(small.fixtures) == 3 * 56 * 4
    assert world.now == SimTime(6, 30) and small.now == SimTime(4, 10)
    assert {lg.utc_offset_hours for lg in world.leagues} == {8, 0, -3}


def test_goals_per_match_near_param(world: World) -> None:
    played = [m for m in world.fixtures if m.ft is not None]
    gpm = np.mean([sum(m.ft) for m in played])
    assert abs(gpm - DEFAULT_PARAMS.goals_per_match) < 0.08
    home_share = sum(m.ft[0] for m in played) / sum(sum(m.ft) for m in played)
    assert abs(home_share - DEFAULT_PARAMS.home_goal_share) < 0.02


def test_close_beats_open_on_truth(world: World) -> None:
    rows = [m for m in world.fixtures if m.odds is not None]
    truth = np.array([m.p_true for m in rows])

    def fair(phase: str) -> np.ndarray:
        inv = np.array([[1 / o for o in m.odds["1x2"][phase].prices] for m in rows])
        return inv / inv.sum(axis=1, keepdims=True)

    assert _kl(truth, fair("close")) < _kl(truth, fair("open"))


def test_margins_near_params(world: World) -> None:
    rows = [m for m in world.fixtures if m.odds is not None]
    over = np.mean([sum(1 / o for o in m.odds["1x2"]["close"].prices) - 1 for m in rows])
    assert abs(over - DEFAULT_PARAMS.margin_1x2) < 0.005


@pytest.mark.parametrize(
    ("flag", "rate"),
    [
        ("dup_id", "dup_fixture_rate"),
        ("float_id", "float_id_rate"),
        ("correction", "correction_rate"),
        ("postponed", "postponed_rate"),
        ("cancelled", "cancelled_rate"),
        ("alias", "alias_rate"),
        ("missing_stats", "missing_stats_rate"),
        ("missing_odds", "missing_odds_rate"),
        ("local_date_only", "local_date_only_rate"),
    ],
)
def test_mess_rates_near_params(world: World, flag: str, rate: str) -> None:
    n = len(world.fixtures)
    got = sum(1 for m in world.fixtures if getattr(m.mess, flag))
    want = getattr(DEFAULT_PARAMS, rate) * n
    assert abs(got - want) <= max(0.5 * want, 3), (flag, got, want)


def test_stray_sport_rows(world: World) -> None:
    want = DEFAULT_PARAMS.stray_sport_rate * len(world.fixtures)
    assert abs(len(world.stray) - want) <= max(0.5 * want, 3)
    assert all(r["sport"] != "football" for r in world.stray)


def test_future_rounds_have_no_results(world: World) -> None:
    now = world.now_dt
    for m in world.fixtures:
        rec = fixture_record(world, m, now)
        later = (m.season, m.round) > (world.now.season, world.now.round)
        if rec is None or not later:
            continue
        assert rec["score"] is None
        assert rec["status_code"] in (0, 2, 3)


def test_open_odds_only_for_next_round(world: World) -> None:
    now = world.now_dt
    nxt = {(m.league_id, m.round) for m in world.fixtures if m.season == 6 and m.round == 31}
    assert nxt
    for m in world.fixtures:
        if m.season == 6 and m.round > 30 and m.odds is not None and not m.mess.postponed:
            visible = m.odds["1x2"]["open"].taken_at <= now
            assert visible == (m.round == 31), (m.round, m.odds["1x2"]["open"].taken_at, now)
            assert m.odds["1x2"]["close"].taken_at > now


def _keys(obj: Any) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def test_no_third_party_field_names(small: World) -> None:
    recs = [fixture_record(small, m, small.now_dt) for m in small.fixtures]
    keys = set().union(*(_keys(r) for r in recs if r is not None))
    assert not keys & BANNED_KEYS


def test_grid_contract(small: World) -> None:
    for m in small.fixtures:
        assert m.grid.shape == (11, 11)
        assert (m.grid >= 0).all()
        assert abs(m.grid.sum() - 1) < 1e-9


def test_planted_signal_changes_only_congested_matches() -> None:
    off = simulate(seed=3, small=True)
    on = simulate(seed=3, small=True, planted_signal=True)
    changed = [a.congested for a, b in zip(off.fixtures, on.fixtures, strict=True) if a.lam != b.lam]
    assert changed and all(changed)
    # the market ignores the planted effect
    assert all(a.p_market == b.p_market for a, b in zip(off.fixtures, on.fixtures, strict=True))


def test_advance_moves_clock(small: World) -> None:
    w = simulate(seed=7, small=True)
    before = w.now_dt
    w.advance(1)
    assert w.now == SimTime(4, 11) and w.now_dt > before


@pytest.mark.parametrize("seed", [7, 11, 23])
def test_no_two_players_in_a_squad_share_a_name(seed: int) -> None:
    w = simulate(seed=seed)
    for t in w.teams:
        names = [p.name for p in w.players if p.team_id == t.team_id]
        assert len(names) == len(set(names)), t.name


def test_heavy_favourite_price_stays_above_one() -> None:
    """A ~97% favourite plus margin would imply more than 100%; books floor the price at 1.01."""
    from pitchedge.world.market import MIN_PRICE, add_margin

    prices = add_margin(np.array([0.975, 0.017, 0.008]), 0.0642)
    assert MIN_PRICE == 1.01 and min(prices) >= MIN_PRICE
    assert 1.0 < sum(1 / x for x in prices) < 1.25
