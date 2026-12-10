"""The as-of rule: a result counts only once it was known, i.e. its version's `known_at` < kick-off.

`known_at` is the provider's own update time for that version (`match_history.provider_updated_at`):
a backfill receives years of history in one go, so the receive time cannot date old facts. A score that
was corrected later is used as first reported until the correction's own time.
"""

from __future__ import annotations

import pandas as pd


def history_before(matches: pd.DataFrame, history: pd.DataFrame, kickoff: pd.Timestamp) -> pd.DataFrame:
    """Each earlier match's latest finished version known strictly before `kickoff`, with its teams."""
    known = history[(history.known_at < kickoff) & (history.status == "finished")]
    latest = known.sort_values(["known_at"]).groupby("match_id", as_index=False).last()
    cols = ["match_id", "league_id", "season", "home_team_id", "away_team_id", "kickoff_utc"]
    out = latest[["match_id", "known_at", "ft_home", "ft_away"]].merge(matches[cols], on="match_id")
    return out[out.kickoff_utc < kickoff].sort_values("kickoff_utc").reset_index(drop=True)
