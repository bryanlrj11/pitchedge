"""What the provider reports about a fixture at a given moment, in the provider's own JSON format.

The format is neutral and of this project's own design: numeric ids, Unix timestamps and status codes
(0 scheduled, 1 finished, 2 postponed, 3 cancelled).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from pitchedge.world.clock import as_utc, season_start
from pitchedge.world.model import TrueMatch, World
from pitchedge.world.names import known_alias, label_variant

SCHEDULED, FINISHED, POSTPONED, CANCELLED = 0, 1, 2, 3
PUBLISH_LEAD = timedelta(days=30)
ANNOUNCE_LEAD = timedelta(days=2)  # postponements and cancellations are announced 2 days ahead
FULL_TIME = timedelta(hours=2)
CORRECTION_DELAY = timedelta(days=2)
LINEUPS_LEAD = timedelta(hours=1)


def _ts(d: datetime) -> int:
    return int(d.timestamp())


def published_at(m: TrueMatch) -> datetime:
    return as_utc(season_start(m.season)) - PUBLISH_LEAD


def state_at(m: TrueMatch, at: datetime) -> dict[str, Any] | None:
    """Status, kick-off, score and last-change time as the provider sees them at `at` (None: unpublished)."""
    pub = published_at(m)
    if at < pub:
        return None
    kickoff, status, score, updated = m.original_kickoff_utc, SCHEDULED, None, pub
    if m.mess.cancelled:
        if at >= m.kickoff_utc - ANNOUNCE_LEAD:
            status, updated = CANCELLED, m.kickoff_utc - ANNOUNCE_LEAD
        return {"kickoff": kickoff, "status": status, "score": None, "updated": updated}
    if m.mess.postponed:
        announce = m.original_kickoff_utc - ANNOUNCE_LEAD
        resched = m.original_kickoff_utc + timedelta(days=1)
        if announce <= at < resched:
            status, updated = POSTPONED, announce
        elif at >= resched:
            kickoff, updated = m.kickoff_utc, resched
    finish = m.kickoff_utc + FULL_TIME
    if at >= finish and m.ft is not None and m.ht is not None:
        status, kickoff, updated = FINISHED, m.kickoff_utc, finish
        ft, ht = m.ft, m.ht
        if m.mess.correction:
            fixed_at = m.kickoff_utc + CORRECTION_DELAY
            if at < fixed_at:
                ft = m.mess.correction
                ht = (min(ht[0], ft[0]), min(ht[1], ft[1]))
            else:
                updated = fixed_at
        score = {"ht": list(ht), "ft": list(ft)}
    return {"kickoff": kickoff, "status": status, "score": score, "updated": updated}


def _label(world: World, m: TrueMatch, side: str) -> str:
    name = world.team(m.home_id if side == "home" else m.away_id).name
    if m.mess.alias and m.mess.alias[0] == side:
        return label_variant(name, m.mess.alias[1])
    return name


def fixture_record(
    world: World, m: TrueMatch, at: datetime, *, detail: bool = False, source_id: int | None = None
) -> dict[str, Any] | None:
    """The fixture as listed (default) or as served by the detail endpoint (`detail=True`).

    `source_id` = the stale duplicate id: that copy froze at publication and never updates.
    """
    stale = source_id is not None and source_id == m.mess.dup_id
    state = state_at(m, published_at(m) if stale else at)
    if state is None:
        return None
    updated: datetime = state["updated"]
    if m.odds is not None and not stale:  # opening prices appearing count as a change to the fixture
        opened = m.odds["1x2"]["open"].taken_at
        if opened <= at:
            updated = max(updated, opened)
    fid: int | float = source_id or m.fixture_id
    if m.mess.float_id and not detail:
        fid = float(fid)
    rec: dict[str, Any] = {
        "fixture_id": fid,
        "competition_id": m.league_id,
        "season": m.season,
        "round": m.round,
    }
    kick: datetime = state["kickoff"]
    if m.mess.local_date_only and not detail:
        offset = timedelta(hours=world.league(m.league_id).utc_offset_hours)
        rec["kickoff_local_date"] = (kick + offset).date().isoformat()
    else:
        rec["kickoff_unix"] = _ts(kick)
    rec |= {
        "home_side": {"label": _label(world, m, "home")},
        "away_side": {"label": _label(world, m, "away")},
        "status_code": state["status"],
        "score": state["score"],
        "sport": "football",
        "updated_unix": _ts(updated),
    }
    return rec


def teams_record(world: World, league_id: int) -> list[dict[str, Any]]:
    out = []
    for t in world.teams:
        if t.league_id == league_id:
            alias = known_alias(t.name)
            out.append(
                {"team_id": t.team_id, "name": t.name, "also_known_as": [alias] if alias != t.name else []}
            )
    return out


def _finished(m: TrueMatch, at: datetime) -> bool:
    return not m.mess.cancelled and at >= m.kickoff_utc + FULL_TIME


def lineups_record(world: World, m: TrueMatch, at: datetime) -> dict[str, Any] | None:
    if m.lineups is None or at < m.kickoff_utc - LINEUPS_LEAD:
        return None
    sides: dict[str, Any] = {}
    for side, tid in (("home", m.home_id), ("away", m.away_id)):
        sides[side] = {
            "label": world.team(tid).name,
            "starters": [_player(world, pid) for pid in m.lineups[side]["starters"]],
            "bench": [_player(world, pid) for pid in m.lineups[side]["bench"]],
        }
    return {"fixture_id": m.fixture_id, **sides}


def _player(world: World, pid: int) -> dict[str, Any]:
    p = world._players[pid]
    return {"player_id": p.player_id, "name": p.name, "position": p.position}


def events_record(m: TrueMatch, at: datetime) -> dict[str, Any] | None:
    if not _finished(m, at):
        return None
    return {
        "fixture_id": m.fixture_id,
        "events": [
            {"minute": e.minute, "kind": e.kind, "side": e.side, "player_id": e.player_id} for e in m.events
        ],
    }


def stats_record(m: TrueMatch, at: datetime) -> dict[str, Any] | None:
    if m.stats is None or not _finished(m, at):
        return None
    return {"fixture_id": m.fixture_id, "home": m.stats["home"], "away": m.stats["away"]}


def odds_record(m: TrueMatch, at: datetime) -> dict[str, Any] | None:
    if m.odds is None:
        return None
    markets = [
        {"market": market, "phase": phase, "taken_unix": _ts(q.taken_at), "prices": list(q.prices)}
        for market, phases in m.odds.items()
        for phase, q in phases.items()
        if q.taken_at <= at
    ]
    if not markets:
        return None
    fid: int | float = float(m.fixture_id) if m.mess.float_id else m.fixture_id
    return {"fixture_id": fid, "markets": markets}


def stray_visible(world: World, at: datetime) -> list[dict[str, Any]]:
    return [r for r in world.stray if r["updated_unix"] <= _ts(at)]
