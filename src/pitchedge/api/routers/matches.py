"""Matches: list with filters, and one match in full."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Engine, text

from pitchedge.api.deps import engine
from pitchedge.api.schemas import Event, LineupPlayer, MatchDetail, MatchPage, MatchSummary
from pitchedge.db.tables import FEATURE_COLUMNS
from pitchedge.markets.devig import shin
from pitchedge.markets.grid import asian_half, btts, one_x_two, over_under

router = APIRouter(tags=["matches"])
Db = Annotated[Engine, Depends(engine)]
DEFAULT_MODEL = "dixon_coles"

BASE = """
select m.match_id, m.league_id, l.name league, m.season, m.round, m.kickoff_utc, m.status,
       th.name home, ta.name away, m.ft_home, m.ft_away, m.ht_home, m.ht_away,
       p.model, p.p_home, p.p_draw, p.p_away,
       o.price_1 c1, o.price_2 c2, o.price_3 c3
from core.match m
join core.league l using (league_id)
join core.team th on th.team_id = m.home_team_id
join core.team ta on ta.team_id = m.away_team_id
left join ml.prediction p on p.match_id = m.match_id and p.model = :model
left join core.odds_snapshot o on o.match_id = m.match_id and o.market = '1x2' and o.phase = 'close'
"""


def _summary(r: Any) -> dict[str, Any]:
    close = shin([r.c1, r.c2, r.c3])[0] if r.c1 is not None else None
    p_model = [r.p_home, r.p_draw, r.p_away] if r.p_home is not None else None
    return {
        "match_id": r.match_id,
        "league_id": r.league_id,
        "league": r.league,
        "season": r.season,
        "round": r.round,
        "kickoff_utc": r.kickoff_utc,
        "status": r.status,
        "home": r.home,
        "away": r.away,
        "ft_home": r.ft_home,
        "ft_away": r.ft_away,
        "model": r.model,
        "p_model": p_model,
        "p_close": close,
    }


def _utc_midnight(d: date) -> datetime:
    """Dates in the API are UTC calendar dates; a bare date would be read in the session's time zone."""
    return datetime.combine(d, time(), tzinfo=UTC)


@router.get("/matches", response_model=MatchPage)
def list_matches(
    db: Db,
    league: int | None = None,
    season: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    model: str = DEFAULT_MODEL,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MatchPage:
    where, params = [], {"model": model, "limit": limit, "offset": offset}
    for col, val in (("m.league_id", league), ("m.season", season), ("m.status", status)):
        if val is not None:
            key = col.split(".")[1]
            where.append(f"{col} = :{key}")
            params[key] = val
    if date_from is not None:
        where.append("m.kickoff_utc >= :date_from")
        params["date_from"] = _utc_midnight(date_from)
    if date_to is not None:
        where.append("m.kickoff_utc < :date_to")
        params["date_to"] = _utc_midnight(date_to + timedelta(days=1))
    clause = (" where " + " and ".join(where)) if where else ""
    with db.connect() as conn:
        total = conn.execute(text(f"select count(*) from core.match m{clause}"), params).scalar_one()
        rows = conn.execute(
            text(f"{BASE}{clause} order by m.kickoff_utc, m.match_id limit :limit offset :offset"), params
        ).fetchall()
    return MatchPage(
        items=[MatchSummary(**_summary(r)) for r in rows], total=total, limit=limit, offset=offset
    )


def _markets(grid: np.ndarray) -> dict[str, list[float]]:
    return {
        "1x2": list(one_x_two(grid)),
        "over_under_2.5": list(over_under(grid, 2.5)),
        "btts": list(btts(grid)),
        "ah_home_-0.5": list(asian_half(grid, -0.5)),
        "ah_home_+0.5": list(asian_half(grid, 0.5)),
    }


@router.get("/matches/{match_id}", response_model=MatchDetail)
def match_detail(match_id: int, db: Db, model: str = DEFAULT_MODEL) -> MatchDetail:
    with db.connect() as conn:
        r = conn.execute(text(f"{BASE} where m.match_id = :id"), {"id": match_id, "model": model}).first()
        if r is None:
            raise HTTPException(404, "unknown match")
        preds = conn.execute(
            text("select model, p_home, p_draw, p_away, grid from ml.prediction where match_id = :id"),
            {"id": match_id},
        ).fetchall()
        odds = conn.execute(
            text(
                "select market, phase, price_1, price_2, price_3 from core.odds_snapshot where match_id = :id"
            ),
            {"id": match_id},
        ).fetchall()
        feats = (
            conn.execute(text("select * from ml.features where match_id = :id"), {"id": match_id})
            .mappings()
            .first()
        )
        events = (
            conn.execute(
                text("""select e.minute, e.kind, t.name team, p.name player from core.match_event e
            join core.team t using (team_id) left join core.player p using (player_id)
            where e.match_id = :id order by e.seq"""),
                {"id": match_id},
            )
            .mappings()
            .all()
        )
        lineups = (
            conn.execute(
                text("""select l.player_id, p.name, l.is_starter starter,
            case when l.team_id = m.home_team_id then 'home' else 'away' end side
            from core.lineup l join core.player p using (player_id) join core.match m using (match_id)
            where l.match_id = :id order by side, not l.is_starter, p.name"""),
                {"id": match_id},
            )
            .mappings()
            .all()
        )
        stats = (
            conn.execute(
                text("""select case when s.team_id = m.home_team_id then 'home' else 'away' end side,
            s.shots, s.shots_on_target, s.possession, s.corners
            from core.team_match_stats s join core.match m using (match_id) where s.match_id = :id"""),
                {"id": match_id},
            )
            .mappings()
            .all()
        )
    chosen = next((p for p in preds if p.model == model), None)
    grid = np.asarray(chosen.grid, dtype=float) if chosen is not None else None
    market = {}
    for o in odds:
        prices = [o.price_1, o.price_2] + ([o.price_3] if o.price_3 is not None else [])
        name = "" if o.market == "1x2" else "ou25_"
        market[f"{name}{o.phase}_shin"] = shin(prices)[0]
    return MatchDetail(
        **_summary(r),
        ht_home=r.ht_home,
        ht_away=r.ht_away,
        grid=grid.tolist() if grid is not None else None,
        markets=_markets(grid) if grid is not None else {},
        models={p.model: [p.p_home, p.p_draw, p.p_away] for p in preds},
        market=market,
        features={c: (feats[c] if feats else None) for c in FEATURE_COLUMNS},
        events=[Event(**e) for e in events],
        lineups={
            side: [
                LineupPlayer(**{k: x[k] for k in ("player_id", "name", "starter")})
                for x in lineups
                if x["side"] == side
            ]
            for side in ("home", "away")
        },
        stats={
            s["side"]: {k: s[k] for k in ("shots", "shots_on_target", "possession", "corners")} for s in stats
        },
    )
