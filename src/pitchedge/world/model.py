"""Data classes for the made-up world (the hidden truth behind the provider's feed)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray

from pitchedge.world.clock import SimTime, now_datetime


@dataclass(frozen=True)
class League:
    league_id: int
    name: str
    utc_offset_hours: int
    home_adv: float


@dataclass(frozen=True)
class Team:
    team_id: int
    league_id: int
    name: str


@dataclass(frozen=True)
class Player:
    player_id: int
    team_id: int
    name: str
    position: str  # G, D, M, F


@dataclass(frozen=True)
class OddsQuote:
    prices: tuple[float, ...]
    taken_at: datetime


@dataclass(frozen=True)
class Event:
    minute: int
    kind: str  # "goal" | "card"
    side: str  # "home" | "away"
    player_id: int


@dataclass(frozen=True)
class Mess:
    """How the feed misreports this fixture. Each field is falsy when the fixture is clean."""

    dup_id: int | None = None  # also listed under this stale second id
    float_id: bool = False  # the list endpoint prints the id as a float
    correction: tuple[int, int] | None = None  # wrong full-time score first reported
    postponed: bool = False  # moved from `original_kickoff_utc` to `kickoff_utc`
    cancelled: bool = False
    alias: tuple[str, str] | None = None  # (side, variant kind) printed instead of the canonical name
    missing_stats: bool = False
    missing_odds: bool = False
    local_date_only: bool = False  # the list endpoint gives only the local kick-off date


@dataclass
class TrueMatch:
    fixture_id: int
    league_id: int
    season: int
    round: int
    home_id: int
    away_id: int
    kickoff_utc: datetime
    original_kickoff_utc: datetime
    rest: tuple[float, float]
    congested: bool
    lam: tuple[float, float]  # goal rates that generated the result
    p_true: tuple[float, float, float]  # true 1X2 from the generating grid
    p_market: tuple[float, float, float]  # what the market starts from (ignores the planted effect)
    grid: NDArray[np.float64]
    ht: tuple[int, int] | None
    ft: tuple[int, int] | None
    events: list[Event]
    stats: dict[str, dict[str, float]] | None
    lineups: dict[str, dict[str, list[int]]] | None
    odds: dict[str, dict[str, OddsQuote]] | None
    mess: Mess = field(default_factory=Mess)


@dataclass
class World:
    seed: int
    leagues: list[League]
    teams: list[Team]
    players: list[Player]
    fixtures: list[TrueMatch]
    stray: list[dict[str, Any]]
    now: SimTime
    n_rounds: int
    n_seasons: int
    planted_signal: bool

    @property
    def now_dt(self) -> datetime:
        return now_datetime(self.now, self.n_rounds)

    def advance(self, rounds: int = 1) -> None:
        """Move the clock forward by whole rounds (results, corrections and postponements follow)."""
        season, rnd = self.now.season, self.now.round
        for _ in range(rounds):
            if rnd < self.n_rounds:
                rnd += 1
            elif season < self.n_seasons:
                season, rnd = season + 1, 1
            else:
                raise ValueError("the world has no more rounds")
        self.now = SimTime(season, rnd)

    def league(self, league_id: int) -> League:
        return next(lg for lg in self.leagues if lg.league_id == league_id)

    def team(self, team_id: int) -> Team:
        return self._teams[team_id]

    def fixture(self, fixture_id: int) -> TrueMatch | None:
        return self._by_id.get(fixture_id)

    def __post_init__(self) -> None:
        self._teams = {t.team_id: t for t in self.teams}
        self._players = {p.player_id: p for p in self.players}
        self._by_id: dict[int, TrueMatch] = {}
        for m in self.fixtures:
            self._by_id[m.fixture_id] = m
            if m.mess.dup_id:
                self._by_id[m.mess.dup_id] = m
