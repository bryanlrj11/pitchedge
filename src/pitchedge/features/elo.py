"""Elo ratings: K=20, home advantage 60 points, start 1500, 0.8 regression to 1500 between seasons."""

from __future__ import annotations

from dataclasses import dataclass, field

K = 20.0
HOME_ADV = 60.0
START = 1500.0
CARRY = 0.8


@dataclass
class Elo:
    ratings: dict[int, float] = field(default_factory=dict)
    seasons: dict[int, int] = field(default_factory=dict)

    def rating(self, team: int, season: int) -> float:
        """Rating going into `season` (one carry-over regression per season gap, none on the first)."""
        r = self.ratings.get(team, START)
        last = self.seasons.get(team)
        if last is not None and season > last:
            r = START + CARRY ** (season - last) * (r - START)
        return r

    def apply(self, home: int, away: int, season: int, home_goals: int, away_goals: int) -> None:
        rh, ra = self.rating(home, season), self.rating(away, season)
        expected = 1.0 / (1.0 + 10 ** ((ra - (rh + HOME_ADV)) / 400.0))
        score = 1.0 if home_goals > away_goals else 0.5 if home_goals == away_goals else 0.0
        delta = K * (score - expected)
        self.ratings[home], self.ratings[away] = rh + delta, ra - delta
        self.seasons[home] = self.seasons[away] = season
