"""Knobs of the made-up world.

The match-level averages were set to look like real top-flight football (goals, home advantage, draws,
first-half share, shot and corner volumes, bookmaker margins and price movement). Only averages are used:
no real rows, teams or matches. The "mess" rates make the feed behave like a real third-party source.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorldParams:
    goals_per_match: float = 2.78
    home_goal_share: float = 0.557
    draw_rate: float = 0.251
    first_half_goal_share: float = 0.442
    shots_per_goal: float = 8.94
    sot_share: float = 0.351
    corners_per_match: float = 9.87
    margin_1x2_open: float = 0.0642
    margin_1x2: float = 0.0522
    margin_ou: float = 0.0559
    open_close_logit_sd: float = 0.121  # how far prices move between open and close
    close_logit_sd: float = 0.10  # how far the close sits from the truth
    # Mess rates (share of fixtures affected)
    dup_fixture_rate: float = 0.02
    float_id_rate: float = 0.02
    correction_rate: float = 0.01
    postponed_rate: float = 0.0065
    cancelled_rate: float = 0.0062
    alias_rate: float = 0.05
    missing_stats_rate: float = 0.0371
    missing_odds_rate: float = 0.0676
    stray_sport_rate: float = 0.003
    local_date_only_rate: float = 0.02


DEFAULT_PARAMS = WorldParams()
