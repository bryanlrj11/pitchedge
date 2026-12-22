"""A model-ready frame built straight from the small world (no database): truth -> as-of features."""

from __future__ import annotations

import pandas as pd

from pitchedge.features.build import compute_features
from pitchedge.world import simulate


def world_frame(seed: int = 7, *, small: bool = True, planted: bool = False) -> pd.DataFrame:
    """Played matches: as-of features, scores, closing prices, true probabilities, congestion flag."""
    w = simulate(seed=seed, small=small, planted_signal=planted)
    played = [m for m in w.fixtures if m.ft is not None and m.kickoff_utc < w.now_dt]
    matches = pd.DataFrame(
        [
            {
                "match_id": m.fixture_id,
                "league_id": m.league_id,
                "season": m.season,
                "home_team_id": m.home_id,
                "away_team_id": m.away_id,
                "kickoff_utc": pd.Timestamp(m.kickoff_utc),
                "open_1": m.odds["1x2"]["open"].prices[0] if m.odds else None,
                "open_2": m.odds["1x2"]["open"].prices[1] if m.odds else None,
                "open_3": m.odds["1x2"]["open"].prices[2] if m.odds else None,
                "close_1": m.odds["1x2"]["close"].prices[0] if m.odds else None,
                "close_2": m.odds["1x2"]["close"].prices[1] if m.odds else None,
                "close_3": m.odds["1x2"]["close"].prices[2] if m.odds else None,
                "p_true_home": m.p_true[0],
                "p_true_draw": m.p_true[1],
                "p_true_away": m.p_true[2],
                "congested": m.congested,
                "ft_home": m.ft[0],
                "ft_away": m.ft[1],
            }
            for m in played
            if m.ft is not None
        ]
    )
    history = matches[["match_id", "kickoff_utc", "ft_home", "ft_away"]].assign(
        known_at=lambda d: d.kickoff_utc + pd.Timedelta(hours=2), status="finished"
    )
    feats = compute_features(
        matches[
            [
                "match_id",
                "league_id",
                "season",
                "home_team_id",
                "away_team_id",
                "kickoff_utc",
                "open_1",
                "open_2",
                "open_3",
            ]
        ],
        history,
    )
    known = history[["match_id", "known_at"]]
    return matches.drop(columns=["open_1", "open_2", "open_3"]).merge(feats, on="match_id").merge(known)
