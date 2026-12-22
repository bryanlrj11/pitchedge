"""Feature build: one sweep through time over kick-offs and result versions, so it is as-of by construction.

Events are ordered by time; at equal times a kick-off comes before a version (strictly-before rule).
State only ever changes on a version event, and a kick-off reads state, so a match's features depend only
on versions known before it started.

A version's time is `known_at`, the provider's own update time for it (`match_history.provider_updated_at`):
a backfill receives years of history in one go, so the receive time cannot date old facts. A score that
was corrected later is used as first reported until the correction's own time.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Engine, and_, delete, insert, select

from pitchedge.db.tables import FEATURE_COLUMNS, match, match_history, odds_snapshot
from pitchedge.db.tables import features as features_table
from pitchedge.features.elo import Elo

LEAGUE_WINDOW = 200
REST_CAP = 30.0
HISTORY_COLUMNS = ["match_id", "known_at", "status", "ft_home", "ft_away"]


@dataclass
class _Known:
    first_known: pd.Timestamp
    kickoff: pd.Timestamp
    league: int
    season: int
    home: int
    away: int
    ft: tuple[int, int]


@dataclass
class _State:
    known: dict[int, _Known] = field(default_factory=dict)
    order: dict[int, list[int]] = field(default_factory=dict)  # league -> match ids in first-known order
    by_team: dict[int, list[tuple[pd.Timestamp, int]]] = field(default_factory=dict)  # sorted by kick-off
    elo: dict[int, Elo] = field(default_factory=dict)

    def add(self, mid: int, m: dict[str, Any], at: pd.Timestamp, ft: tuple[int, int]) -> None:
        old = self.known.get(mid)
        if old is not None:
            if old.ft == ft:
                return
            old.ft = ft  # correction: rebuild that league's ratings in the same order
            self.elo[old.league] = self._rebuild(old.league)
            return
        k = _Known(
            at, m["kickoff_utc"], m["league_id"], m["season"], m["home_team_id"], m["away_team_id"], ft
        )
        self.known[mid] = k
        self.order.setdefault(k.league, []).append(mid)
        for t in (k.home, k.away):
            bisect.insort(self.by_team.setdefault(t, []), (k.kickoff, mid))
        self.elo.setdefault(k.league, Elo()).apply(k.home, k.away, k.season, *ft)

    def _rebuild(self, league: int) -> Elo:
        elo = Elo()
        for mid in self.order[league]:
            k = self.known[mid]
            elo.apply(k.home, k.away, k.season, *k.ft)
        return elo


def _form(state: _State, team: int, before: pd.Timestamp, n: int) -> tuple[float, float]:
    games = state.by_team.get(team, [])
    idx = bisect.bisect_left(games, (before, -1))
    recent = games[max(0, idx - n) : idx]
    if not recent:
        return np.nan, np.nan
    gf = ga = 0
    for _, mid in recent:
        k = state.known[mid]
        h, a = k.ft
        gf, ga = (gf + h, ga + a) if k.home == team else (gf + a, ga + h)
    return gf / len(recent), ga / len(recent)


def _rest(state: _State, team: int, before: pd.Timestamp) -> float:
    games = state.by_team.get(team, [])
    idx = bisect.bisect_left(games, (before, -1))
    if idx == 0:
        return REST_CAP
    gap: float = (before - games[idx - 1][0]).total_seconds() / 86400.0
    return min(gap, REST_CAP)


def _league_rates(state: _State, league: int) -> tuple[float, float]:
    ids = state.order.get(league, [])[-LEAGUE_WINDOW:]
    if not ids:
        return np.nan, np.nan
    goals = np.array([state.known[i].ft for i in ids], dtype=float)
    return float(goals[:, 0].mean()), float(goals[:, 1].mean())


def _open_probs(row: dict[str, Any]) -> tuple[float, float, float]:
    raw = [row.get(c) for c in ("open_1", "open_2", "open_3")]
    if any(p is None or pd.isna(p) for p in raw):
        return np.nan, np.nan, np.nan
    prices = [float(p) for p in raw if p is not None]
    if min(prices) <= 1:
        return np.nan, np.nan, np.nan
    inv = np.array([1.0 / p for p in prices])
    p = inv / inv.sum()
    return float(p[0]), float(p[1]), float(p[2])


def compute_features(matches: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """One row per match in `matches`, with FEATURE_COLUMNS, from versions in `history` known before it."""
    history = history.reindex(columns=[*HISTORY_COLUMNS, *history.columns.difference(HISTORY_COLUMNS)])
    info = {int(r["match_id"]): r for r in matches.to_dict("records")}
    events: list[tuple[pd.Timestamp, int, int, int]] = [
        (r["kickoff_utc"], 0, mid, -1) for mid, r in info.items()
    ]
    fin = history[
        (history.status == "finished") & history.ft_home.notna() & history.match_id.isin(info.keys())
    ]
    for i, (mid, t) in enumerate(zip(fin.match_id.to_numpy(), fin.known_at, strict=True)):
        events.append((t, 1, int(mid), i))
    events.sort(key=lambda e: (e[0], e[1], e[2], e[3]))
    scores = list(zip(fin.ft_home.astype(int).to_numpy(), fin.ft_away.astype(int).to_numpy(), strict=True))

    state = _State()
    rows = []
    for t, kind, mid, i in events:
        m = info[mid]
        if kind == 1:
            state.add(mid, m, t, (int(scores[i][0]), int(scores[i][1])))
            continue
        lg, season, h, a = m["league_id"], m["season"], m["home_team_id"], m["away_team_id"]
        elo = state.elo.get(lg, Elo())
        eh, ea = elo.rating(h, season), elo.rating(a, season)
        gf5h, ga5h = _form(state, h, t, 5)
        gf10h, ga10h = _form(state, h, t, 10)
        gf5a, ga5a = _form(state, a, t, 5)
        gf10a, ga10a = _form(state, a, t, 10)
        lh, la = _league_rates(state, lg)
        ph, pd_, pa = _open_probs(m)
        rows.append(
            (
                mid,
                eh,
                ea,
                eh - ea,
                gf5h,
                ga5h,
                gf10h,
                ga10h,
                gf5a,
                ga5a,
                gf10a,
                ga10a,
                _rest(state, h, t),
                _rest(state, a, t),
                lh,
                la,
                ph,
                pd_,
                pa,
            )
        )
    out = pd.DataFrame(rows, columns=["match_id", *FEATURE_COLUMNS])
    return out.sort_values("match_id").reset_index(drop=True)


def load_inputs(engine: Engine) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Schedule plus opening 1X2 prices taken before kick-off, and every result version."""
    o = odds_snapshot
    q = select(
        match.c.match_id,
        match.c.league_id,
        match.c.season,
        match.c.home_team_id,
        match.c.away_team_id,
        match.c.kickoff_utc,
        o.c.price_1.label("open_1"),
        o.c.price_2.label("open_2"),
        o.c.price_3.label("open_3"),
    ).select_from(
        match.outerjoin(
            o,
            and_(
                o.c.match_id == match.c.match_id,
                o.c.market == "1x2",
                o.c.phase == "open",
                o.c.taken_at < match.c.kickoff_utc,
            ),
        )
    )
    hq = select(
        match_history.c.match_id,
        match_history.c.provider_updated_at.label("known_at"),
        match_history.c.status,
        match_history.c.ft_home,
        match_history.c.ft_away,
    )
    with engine.connect() as conn:
        matches = pd.DataFrame(conn.execute(q).mappings().all())
        history = pd.DataFrame(conn.execute(hq).mappings().all())
    for df, col in ((matches, "kickoff_utc"), (history, "known_at")):
        df[col] = pd.to_datetime(df[col], utc=True)
    return matches, history


def write(engine: Engine, df: pd.DataFrame) -> int:
    now = datetime.now(UTC)
    clean = df.astype(object).where(df.notna(), None)
    rows = [{**r, "built_at": now} for r in clean.to_dict("records")]
    with engine.begin() as conn:
        conn.execute(delete(features_table))
        if rows:
            conn.execute(insert(features_table), rows)
    return len(rows)
