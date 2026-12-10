"""All tables, as SQLAlchemy Core.

Schemas: `staging` (raw landing), `core` (cleaned truth), `ops` (runs, checks, review queues),
`ml` (features, predictions, evaluation).
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

SCHEMAS = ("staging", "core", "ops", "ml")
metadata = MetaData()

TS = DateTime(timezone=True)

# --- staging -------------------------------------------------------------------------------------
raw_pull = Table(
    "raw_pull",
    metadata,
    Column("pull_id", BigInteger, Identity(), primary_key=True),
    Column("received_at", TS, nullable=False),
    Column("endpoint", Text, nullable=False),
    Column("params", JSONB, nullable=False, server_default="{}"),
    Column("status", Integer, nullable=False),
    Column("payload", JSONB),
    Column("processed_at", TS),
    schema="staging",
)

# --- core ----------------------------------------------------------------------------------------
league = Table(
    "league",
    metadata,
    Column("league_id", Integer, primary_key=True),
    Column("name", Text, nullable=False),
    Column("utc_offset_hours", Integer, nullable=False),
    schema="core",
)

team = Table(
    "team",
    metadata,
    Column("team_id", Integer, primary_key=True),
    Column("league_id", Integer, ForeignKey("core.league.league_id"), nullable=False),
    Column("name", Text, nullable=False),
    UniqueConstraint("league_id", "name"),
    schema="core",
)

team_alias = Table(
    "team_alias",
    metadata,
    Column("league_id", Integer, nullable=False),
    Column("alias_norm", Text, nullable=False),
    Column("team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    PrimaryKeyConstraint("league_id", "alias_norm"),
    schema="core",
)

player = Table(
    "player",
    metadata,
    Column("player_id", Integer, primary_key=True),
    Column("team_id", Integer, ForeignKey("core.team.team_id")),
    Column("name", Text, nullable=False),
    schema="core",
)

match = Table(
    "match",
    metadata,
    Column("match_id", BigInteger, Identity(), primary_key=True),
    Column("league_id", Integer, ForeignKey("core.league.league_id"), nullable=False),
    Column("season", Integer, nullable=False),
    Column("round", Integer, nullable=False),
    Column("home_team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    Column("away_team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    Column("kickoff_utc", TS),
    Column("kickoff_date_utc", Date, nullable=False),
    Column("status", Text, nullable=False),
    Column("ht_home", Integer),
    Column("ht_away", Integer),
    Column("ft_home", Integer),
    Column("ft_away", Integer),
    Column("provider_updated_at", TS, nullable=False),
    Column("received_at", TS, nullable=False),
    UniqueConstraint(
        "league_id", "home_team_id", "away_team_id", "kickoff_date_utc", name="match_natural_key"
    ),
    schema="core",
)

match_history = Table(
    "match_history",
    metadata,
    Column("version_id", BigInteger, Identity(), primary_key=True),
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("received_at", TS, nullable=False),
    Column("provider_updated_at", TS, nullable=False),
    Column("status", Text, nullable=False),
    Column("kickoff_utc", TS),
    Column("ht_home", Integer),
    Column("ht_away", Integer),
    Column("ft_home", Integer),
    Column("ft_away", Integer),
    UniqueConstraint("match_id", "provider_updated_at", name="match_history_version"),
    schema="core",
)

match_source_id = Table(
    "match_source_id",
    metadata,
    Column("source_id", BigInteger, primary_key=True),
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    schema="core",
)

lineup = Table(
    "lineup",
    metadata,
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    Column("player_id", Integer, ForeignKey("core.player.player_id"), nullable=False),
    Column("is_starter", Boolean, nullable=False),
    PrimaryKeyConstraint("match_id", "player_id"),
    schema="core",
)

match_event = Table(
    "match_event",
    metadata,
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("seq", Integer, nullable=False),
    Column("minute", Integer, nullable=False),
    Column("kind", Text, nullable=False),
    Column("team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    Column("player_id", Integer),
    PrimaryKeyConstraint("match_id", "seq"),
    schema="core",
)

team_match_stats = Table(
    "team_match_stats",
    metadata,
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("team_id", Integer, ForeignKey("core.team.team_id"), nullable=False),
    Column("shots", Integer),
    Column("shots_on_target", Integer),
    Column("possession", Float),
    Column("corners", Integer),
    PrimaryKeyConstraint("match_id", "team_id"),
    schema="core",
)

odds_snapshot = Table(
    "odds_snapshot",
    metadata,
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("market", Text, nullable=False),  # "1x2" | "ou25"
    Column("phase", Text, nullable=False),  # "open" | "close"
    Column("taken_at", TS, nullable=False),
    Column("price_1", Float, nullable=False),
    Column("price_2", Float, nullable=False),
    Column("price_3", Float),
    PrimaryKeyConstraint("match_id", "market", "phase"),
    schema="core",
)

# --- ops -----------------------------------------------------------------------------------------
pipeline_run = Table(
    "pipeline_run",
    metadata,
    Column("run_id", BigInteger, Identity(), primary_key=True),
    Column("stage", Text, nullable=False),
    Column("started_at", TS, nullable=False),
    Column("ended_at", TS),
    Column("status", Text, nullable=False),
    Column("rows_in", Integer),
    Column("rows_out", Integer),
    Column("detail", JSONB, nullable=False, server_default="{}"),
    schema="ops",
)

quality_result = Table(
    "quality_result",
    metadata,
    Column("result_id", BigInteger, Identity(), primary_key=True),
    Column("checked_at", TS, nullable=False),
    Column("check_name", Text, nullable=False),
    Column("severity", Text, nullable=False),
    Column("passed", Boolean, nullable=False),
    Column("detail", Text, nullable=False, server_default=""),
    schema="ops",
)

name_review = Table(
    "name_review",
    metadata,
    Column("league_id", Integer, nullable=False),
    Column("label", Text, nullable=False),
    Column("first_seen", TS, nullable=False),
    Column("times_seen", Integer, nullable=False, server_default="1"),
    Column("resolved_team_id", Integer),
    PrimaryKeyConstraint("league_id", "label"),
    schema="ops",
)

collector_checkpoint = Table(
    "collector_checkpoint",
    metadata,
    Column("key", Text, primary_key=True),
    Column("state", JSONB, nullable=False),
    Column("updated_at", TS, nullable=False),
    schema="ops",
)

# --- ml ------------------------------------------------------------------------------------------
FEATURE_COLUMNS = (
    "elo_home",
    "elo_away",
    "elo_diff",
    "gf5_home",
    "ga5_home",
    "gf10_home",
    "ga10_home",
    "gf5_away",
    "ga5_away",
    "gf10_away",
    "ga10_away",
    "rest_home",
    "rest_away",
    "league_home_rate",
    "league_away_rate",
    "open_p_home",
    "open_p_draw",
    "open_p_away",
)

features = Table(
    "features",
    metadata,
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), primary_key=True),
    *(Column(name, Float) for name in FEATURE_COLUMNS),
    Column("built_at", TS, nullable=False),
    schema="ml",
)

prediction = Table(
    "prediction",
    metadata,
    Column("model", Text, nullable=False),
    Column("match_id", BigInteger, ForeignKey("core.match.match_id"), nullable=False),
    Column("season", Integer, nullable=False),
    Column("p_home", Float, nullable=False),
    Column("p_draw", Float, nullable=False),
    Column("p_away", Float, nullable=False),
    Column("p_over25", Float, nullable=False),
    Column("p_btts", Float, nullable=False),
    Column("grid", JSONB, nullable=False),
    PrimaryKeyConstraint("model", "match_id"),
    schema="ml",
)

evaluation = Table(
    "evaluation",
    metadata,
    Column("model", Text, nullable=False),
    Column("season", Integer, nullable=False),  # 0 = all test seasons pooled
    Column("metric", Text, nullable=False),
    Column("value", Float, nullable=False),
    Column("ci_lo", Float),
    Column("ci_hi", Float),
    Column("n", Integer, nullable=False),
    Column("detail", JSONB, nullable=False, server_default="{}"),
    PrimaryKeyConstraint("model", "season", "metric"),
    schema="ml",
)
