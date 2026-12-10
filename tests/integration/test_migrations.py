from __future__ import annotations

import pytest
from sqlalchemy import inspect

pytestmark = pytest.mark.integration

EXPECTED = {
    "staging": {"raw_pull"},
    "core": {
        "league",
        "team",
        "team_alias",
        "player",
        "match",
        "match_history",
        "match_source_id",
        "lineup",
        "match_event",
        "team_match_stats",
        "odds_snapshot",
    },
    "ops": {"pipeline_run", "quality_result", "name_review", "collector_checkpoint"},
    "ml": {"features", "prediction", "evaluation"},
}


def test_upgrade_creates_all_tables(fresh_db: str) -> None:
    from pitchedge.db.engine import get_engine

    insp = inspect(get_engine(fresh_db))
    for schema, tables in EXPECTED.items():
        assert tables <= set(insp.get_table_names(schema=schema)), schema


def test_match_natural_key_unique(fresh_db: str) -> None:
    from pitchedge.db.engine import get_engine

    insp = inspect(get_engine(fresh_db))
    uniques = insp.get_unique_constraints("match", schema="core")
    cols = [tuple(u["column_names"]) for u in uniques]
    assert ("league_id", "home_team_id", "away_team_id", "kickoff_date_utc") in cols
