"""The simulated calendar: seasons, round dates and the demo's "now"."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

FIRST_SEASON_START = date(2020, 8, 8)  # a Saturday; fictional calendar


@dataclass(frozen=True, order=True)
class SimTime:
    """The clock reads 'after round `round` of season `season` has been played'."""

    season: int
    round: int


def season_start(season: int) -> date:
    """Saturday on or after 8 August of the season's first year."""
    d = date(FIRST_SEASON_START.year + season - 1, 8, 8)
    return d + timedelta(days=(5 - d.weekday()) % 7)


def round_dates(season: int, n_rounds: int) -> list[date]:
    """Weekend rounds with a midweek round every fifth round (3-4 days of rest around it)."""
    out = [season_start(season)]
    for r in range(2, n_rounds + 1):
        if r % 5 == 0:
            gap = 4  # Saturday -> Wednesday
        elif (r - 1) % 5 == 0:
            gap = 3  # Wednesday -> Saturday
        else:
            gap = 7
        out.append(out[-1] + timedelta(days=gap))
    return out


def as_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def now_datetime(t: SimTime, n_rounds: int) -> datetime:
    """Noon UTC the day after round `t.round` (every match of that round has finished)."""
    return as_utc(round_dates(t.season, n_rounds)[t.round - 1]) + timedelta(hours=36)
