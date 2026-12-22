"""Response models. Everything the API returns is typed here."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel

# Times always leave the API in UTC, whatever time zone the database session uses.
UtcDatetime = Annotated[datetime, AfterValidator(lambda d: d.astimezone(UTC))]


class Health(BaseModel):
    status: str
    database: bool


class League(BaseModel):
    league_id: int
    name: str
    utc_offset_hours: float
    teams: int


class MatchSummary(BaseModel):
    match_id: int
    league_id: int
    league: str
    season: int
    round: int
    kickoff_utc: UtcDatetime
    status: str
    home: str
    away: str
    ft_home: int | None
    ft_away: int | None
    model: str | None
    p_model: list[float] | None  # home, draw, away
    p_close: list[float] | None  # closing price, Shin margin removal


class MatchPage(BaseModel):
    items: list[MatchSummary]
    total: int
    limit: int
    offset: int


class Event(BaseModel):
    minute: int
    kind: str
    team: str
    player: str | None


class LineupPlayer(BaseModel):
    player_id: int
    name: str
    starter: bool


class MatchDetail(MatchSummary):
    ht_home: int | None
    ht_away: int | None
    grid: list[list[float]] | None
    markets: dict[str, list[float]]
    models: dict[str, list[float]]
    market: dict[str, list[float]]
    features: dict[str, float | None]
    events: list[Event]
    lineups: dict[str, list[LineupPlayer]]
    stats: dict[str, dict[str, float | None]]


class EvalRow(BaseModel):
    model: str
    season: int
    metric: str
    value: float
    ci_lo: float | None
    ci_hi: float | None
    n: int
    detail: dict[str, Any]


class ModelReport(BaseModel):
    rows: list[EvalRow]


class PipelineRun(BaseModel):
    run_id: int
    stage: str
    started_at: UtcDatetime
    ended_at: UtcDatetime | None
    status: str
    rows_in: int | None
    rows_out: int | None
    detail: dict[str, Any]


class QualityCheck(BaseModel):
    check_name: str
    severity: str
    passed: bool
    detail: str
    checked_at: UtcDatetime


class NameReview(BaseModel):
    league_id: int
    label: str
    first_seen: UtcDatetime
    resolved_team_id: int | None


class QualityReport(BaseModel):
    checks: list[QualityCheck]
    name_review: list[NameReview]
    collector: dict[str, Any]
