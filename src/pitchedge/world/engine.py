"""Generate the whole made-up world from a seed."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

import numpy as np

from pitchedge.markets.grid import one_x_two, over_under, poisson_grid
from pitchedge.world.clock import SimTime, as_utc, round_dates, season_start
from pitchedge.world.market import make_odds
from pitchedge.world.mess import draw_mess
from pitchedge.world.model import Event, League, Mess, Player, Team, TrueMatch, World
from pitchedge.world.names import LEAGUES, squad_names, team_names
from pitchedge.world.params import DEFAULT_PARAMS, WorldParams
from pitchedge.world.schedule import double_round_robin

RHO = -0.08  # Dixon-Coles low-score correction
STRENGTH_SD = 0.22
WALK_SD = 0.02
SEASON_CARRY = 0.8
PLANTED_FACTOR = 0.50  # congested fixtures score half the goals; the market does not know (sized so the
# residual test can find it in ~5,000 test matches: at 0.8 it cannot, z about -0.3 to -2)
CONGESTION_DAYS = 4.0
SQUAD = ("G",) * 2 + ("D",) * 7 + ("M",) * 7 + ("F",) * 6
XI = {"G": 1, "D": 4, "M": 4, "F": 2}
LOCAL_KICKOFFS = (12.5, 15.0, 17.5, 20.0, 21.5)
CARDS_PER_SIDE = 1.9
INJURY_RATE = 0.015


def _mu(params: WorldParams, home_adv: float) -> float:
    """Log base rate so the average match has `goals_per_match` goals."""
    spread = math.exp(STRENGTH_SD**2 * 1.15)  # E[exp(a - d)] incl. drift
    return math.log(params.goals_per_match / ((math.exp(home_adv) + 1) * spread))


def simulate(
    seed: int = 7,
    *,
    small: bool = False,
    planted_signal: bool = False,
    params: WorldParams = DEFAULT_PARAMS,
) -> World:
    """Build a deterministic world: 3 leagues x 20 teams x 6 seasons (small: 8 teams x 4 seasons)."""
    rng = np.random.default_rng(seed)
    n_teams, n_seasons = (8, 4) if small else (20, 6)
    n_rounds = 2 * (n_teams - 1)
    now = SimTime(4, 10) if small else SimTime(6, 30)
    base_adv = math.log(params.home_goal_share / (1 - params.home_goal_share))

    leagues = [
        League(i + 1, name, off, base_adv + float(rng.uniform(-0.03, 0.03)))
        for i, (name, off) in enumerate(LEAGUES)
    ]
    names = team_names(rng, n_teams * len(leagues))
    teams: list[Team] = []
    players: list[Player] = []
    for li, lg in enumerate(leagues):
        for j in range(n_teams):
            t = Team(lg.league_id * 100 + j + 1, lg.league_id, names[li * n_teams + j])
            teams.append(t)
            names_k = squad_names(rng, len(SQUAD))
            players += [
                Player(t.team_id * 100 + k + 1, t.team_id, names_k[k], pos) for k, pos in enumerate(SQUAD)
            ]
    squad = {t.team_id: [p for p in players if p.team_id == t.team_id] for t in teams}

    att = {t.team_id: float(rng.normal(0, STRENGTH_SD)) for t in teams}
    dfn = {t.team_id: float(rng.normal(0, STRENGTH_SD)) for t in teams}
    injured_until: dict[int, int] = {p.player_id: -1 for p in players}
    last_kick: dict[int, datetime] = {}
    fixtures: list[TrueMatch] = []
    next_id, next_dup, slot = 1000, 900_000, 0

    for season in range(1, n_seasons + 1):
        if season > 1:
            for tid in att:
                att[tid] = SEASON_CARRY * att[tid] + float(rng.normal(0, 0.08))
                dfn[tid] = SEASON_CARRY * dfn[tid] + float(rng.normal(0, 0.08))
        dates = round_dates(season, n_rounds)
        sched = {
            lg.league_id: double_round_robin([t.team_id for t in teams if t.league_id == lg.league_id], rng)
            for lg in leagues
        }
        for r in range(1, n_rounds + 1):
            slot += 1
            open_at = (
                as_utc(dates[r - 2]) + timedelta(days=1)
                if r > 1
                else as_utc(season_start(season)) - timedelta(days=6)
            )
            for lg in leagues:
                mu = _mu(params, lg.home_adv)
                for home, away in sched[lg.league_id][r - 1]:
                    next_id += int(rng.integers(1, 4))
                    local = float(rng.choice(LOCAL_KICKOFFS))
                    kick = as_utc(dates[r - 1]) + timedelta(hours=local - lg.utc_offset_hours)
                    rest = tuple(
                        min((kick - last_kick[t]).total_seconds() / 86400, 30.0) if t in last_kick else 30.0
                        for t in (home, away)
                    )
                    last_kick[home] = last_kick[away] = kick
                    congested = rest[0] < CONGESTION_DAYS and rest[1] < CONGESTION_DAYS
                    base = (
                        math.exp(mu + lg.home_adv + att[home] - dfn[away]),
                        math.exp(mu + att[away] - dfn[home]),
                    )
                    lam = (
                        (base[0] * PLANTED_FACTOR, base[1] * PLANTED_FACTOR)
                        if planted_signal and congested
                        else base
                    )
                    m_rng = np.random.default_rng([seed, next_id])
                    fixtures.append(
                        _play(
                            m_rng,
                            params,
                            next_id,
                            lg,
                            season,
                            r,
                            home,
                            away,
                            kick,
                            open_at,
                            (rest[0], rest[1]),
                            congested,
                            base,
                            lam,
                            att,
                            squad,
                            injured_until,
                            slot,
                            next_dup,
                        )
                    )
                    if fixtures[-1].mess.dup_id:
                        next_dup += 1
            for tid in att:
                att[tid] += float(rng.normal(0, WALK_SD))
                dfn[tid] += float(rng.normal(0, WALK_SD))

    stray = _stray_rows(rng, params, leagues, fixtures)
    return World(seed, leagues, teams, players, fixtures, stray, now, n_rounds, n_seasons, planted_signal)


def _play(
    rng: np.random.Generator,
    params: WorldParams,
    fixture_id: int,
    lg: League,
    season: int,
    rnd: int,
    home: int,
    away: int,
    kick: datetime,
    open_at: datetime,
    rest: tuple[float, float],
    congested: bool,
    base: tuple[float, float],
    lam: tuple[float, float],
    att: dict[int, float],
    squad: dict[int, list[Player]],
    injured_until: dict[int, int],
    slot: int,
    next_dup: int,
) -> TrueMatch:
    grid = poisson_grid(lam[0], lam[1], RHO)
    market_grid = poisson_grid(base[0], base[1], RHO)
    p_true, p_market = one_x_two(grid), one_x_two(market_grid)
    idx = int(rng.choice(grid.size, p=grid.ravel()))
    ft = (idx // grid.shape[1], idx % grid.shape[1])
    mess = draw_mess(rng, params, next_dup, ft)

    original = kick
    if mess.postponed:
        kick = kick + timedelta(days=int(rng.integers(17, 25)))
    if mess.cancelled:
        return TrueMatch(
            fixture_id,
            lg.league_id,
            season,
            rnd,
            home,
            away,
            kick,
            original,
            rest,
            congested,
            lam,
            p_true,
            p_market,
            grid,
            None,
            None,
            [],
            None,
            None,
            None,
            mess,
        )

    share = params.first_half_goal_share
    ht = (int(rng.binomial(ft[0], share)), int(rng.binomial(ft[1], share)))
    lineups = {
        side: _lineup(rng, squad[tid], injured_until, slot) for side, tid in (("home", home), ("away", away))
    }
    events = _events(rng, ft, ht, lineups)
    stats = None if mess.missing_stats else _stats(rng, params, lam, att[home] - att[away], ft)
    odds = None
    if not mess.missing_odds:
        odds = make_odds(
            rng, p_market, over_under(market_grid)[0], params, open_at, kick - timedelta(minutes=5)
        )
    return TrueMatch(
        fixture_id,
        lg.league_id,
        season,
        rnd,
        home,
        away,
        kick,
        original,
        rest,
        congested,
        lam,
        p_true,
        p_market,
        grid,
        ht,
        ft,
        events,
        stats,
        lineups,
        odds,
        mess,
    )


def _lineup(
    rng: np.random.Generator, squad: list[Player], injured_until: dict[int, int], slot: int
) -> dict[str, list[int]]:
    """Best available XI by squad order, with a little rotation; injuries come and go."""
    fit = [p for p in squad if injured_until[p.player_id] < slot]
    starters: list[int] = []
    for pos, k in XI.items():
        options = [p.player_id for p in fit if p.position == pos]
        if len(options) > k and rng.random() < 0.3:
            i = int(rng.integers(0, k))
            options[i], options[k] = options[k], options[i]
        starters += options[:k]
    bench = [p.player_id for p in fit if p.player_id not in starters][:7]
    for pid in starters:
        if rng.random() < INJURY_RATE:
            injured_until[pid] = slot + int(rng.integers(1, 7))
    return {"starters": starters, "bench": bench}


def _events(
    rng: np.random.Generator,
    ft: tuple[int, int],
    ht: tuple[int, int],
    lineups: dict[str, dict[str, list[int]]],
) -> list[Event]:
    out: list[Event] = []
    for side, goals, first in (("home", ft[0], ht[0]), ("away", ft[1], ht[1])):
        xi = lineups[side]["starters"]
        for g in range(goals):
            minute = int(rng.integers(1, 46)) if g < first else int(rng.integers(46, 91))
            out.append(Event(minute, "goal", side, int(rng.choice(xi[5:]))))
        for _ in range(int(rng.poisson(CARDS_PER_SIDE))):
            out.append(Event(int(rng.integers(1, 91)), "card", side, int(rng.choice(xi))))
    return sorted(out, key=lambda e: (e.minute, e.side))


def _stats(
    rng: np.random.Generator,
    params: WorldParams,
    lam: tuple[float, float],
    att_diff: float,
    ft: tuple[int, int],
) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    poss_home = float(np.clip(50 + 15 * math.tanh(att_diff) + rng.normal(0, 4), 25, 75))
    for side, rate, goals, poss in (
        ("home", lam[0], ft[0], poss_home),
        ("away", lam[1], ft[1], 100 - poss_home),
    ):
        shots = max(int(rng.poisson(rate * params.shots_per_goal)), goals)
        sot = min(max(int(rng.binomial(shots, params.sot_share)), goals), shots)
        corners = int(rng.poisson(params.corners_per_match / 2 * rate / (sum(lam) / 2)))
        out[side] = {"shots": shots, "shots_on_target": sot, "possession": round(poss, 1), "corners": corners}
    return out


def _stray_rows(
    rng: np.random.Generator, params: WorldParams, leagues: list[League], fixtures: list[TrueMatch]
) -> list[dict[str, object]]:
    """Rows from another sport that a careless feed mixes in."""
    n = int(rng.binomial(len(fixtures), params.stray_sport_rate))
    rows: list[dict[str, object]] = []
    for k in range(n):
        m = fixtures[int(rng.integers(len(fixtures)))]
        rows.append(
            {
                "fixture_id": 800_000 + k,
                "competition_id": m.league_id,
                "season": m.season,
                "round": m.round,
                "kickoff_unix": int(m.kickoff_utc.timestamp()) + 3600,
                "home_side": {"label": f"Futsal Club {k * 2 + 1}"},
                "away_side": {"label": f"Futsal Club {k * 2 + 2}"},
                "status_code": 1,
                "score": {"ht": [2, 3], "ft": [5, 4]},
                "sport": "futsal",
                "updated_unix": int(m.kickoff_utc.timestamp()) + 4 * 3600,
            }
        )
    return rows


__all__ = ["Mess", "simulate"]
