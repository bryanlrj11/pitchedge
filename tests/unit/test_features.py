"""As-of feature rules on small hand-made frames."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from pitchedge.features.asof import history_before
from pitchedge.features.build import compute_features
from pitchedge.features.elo import HOME_ADV, Elo, K

T0 = pd.Timestamp("2024-08-10 07:00", tz="UTC")


def _matches(rows: list[tuple[int, int, int, pd.Timestamp]], league: int = 1) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "match_id": mid,
                "league_id": league,
                "season": 1,
                "home_team_id": h,
                "away_team_id": a,
                "kickoff_utc": k,
                "open_1": None,
                "open_2": None,
                "open_3": None,
            }
            for mid, h, a, k in rows
        ]
    )


def _history(rows: list[tuple[int, pd.Timestamp, int, int]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"match_id": mid, "known_at": t, "status": "finished", "ft_home": h, "ft_away": a}
            for mid, t, h, a in rows
        ]
    )


def test_elo_textbook_update() -> None:
    elo = Elo()
    elo.apply(home=1, away=2, season=1, home_goals=1, away_goals=0)
    expected = 1 / (1 + 10 ** (-HOME_ADV / 400))
    assert K == 20 and HOME_ADV == 60
    assert elo.rating(1, 1) == pytest.approx(1500 + 20 * (1 - expected))
    assert elo.rating(2, 1) == pytest.approx(1500 - 20 * (1 - expected))
    assert elo.rating(1, 2) == pytest.approx(1500 + 0.8 * 20 * (1 - expected))  # season carry-over


def test_late_correction_not_used() -> None:
    m = _matches(
        [(1, 10, 20, T0), (2, 10, 30, T0 + pd.Timedelta(days=1)), (3, 10, 40, T0 + pd.Timedelta(days=4))]
    )
    h = _history(
        [
            (1, T0 + pd.Timedelta(hours=2), 1, 0),  # first report
            (1, T0 + pd.Timedelta(days=2), 0, 3),  # corrected two days later
        ]
    )
    f = compute_features(m, h).set_index("match_id")
    assert f.loc[2, "gf5_home"] == 1.0 and f.loc[2, "ga5_home"] == 0.0
    assert f.loc[3, "gf5_home"] == 0.0 and f.loc[3, "ga5_home"] == 3.0
    seen = history_before(m, h, T0 + pd.Timedelta(days=1))
    assert seen[["ft_home", "ft_away"]].values.tolist() == [[1, 0]]


def test_timezone_same_local_date() -> None:
    """UTC+8 league: 12:30 and 20:00 local on the same local date. The later one never feeds the earlier."""
    early = pd.Timestamp("2024-08-10 04:30", tz="UTC")
    late = pd.Timestamp("2024-08-10 12:00", tz="UTC")
    m = _matches([(1, 10, 20, late), (2, 30, 10, early)])
    h = _history([(1, late + pd.Timedelta(hours=2), 5, 0)])
    f = compute_features(m, h).set_index("match_id")
    assert math.isnan(f.loc[2, "gf5_away"])
    assert f.loc[2, "elo_away"] == 1500.0


def test_open_odds_demargined() -> None:
    m = _matches([(1, 10, 20, T0)])
    m.loc[0, ["open_1", "open_2", "open_3"]] = [2.0, 3.2, 3.8]
    f = compute_features(m, _history([])).iloc[0]
    assert f.open_p_home + f.open_p_draw + f.open_p_away == pytest.approx(1.0)
    assert f.open_p_home > f.open_p_away
