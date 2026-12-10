"""Each check is one SQL query that counts offending rows; zero offenders = passed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Engine, insert, text

from pitchedge.db.tables import quality_result


@dataclass(frozen=True)
class QualityResult:
    name: str
    severity: str  # "error" stops the pipeline, "warning" is reported
    passed: bool
    detail: str


class QualityError(RuntimeError):
    pass


# name -> (severity, SQL returning the number of offending rows, description)
CHECKS: dict[str, tuple[str, str, str]] = {
    "natural_key_unique": (
        "error",
        """
        select count(*) from (select 1 from core.match
        group by league_id, home_team_id, away_team_id, kickoff_date_utc having count(*) > 1) d""",
        "one match per league, home, away and UTC kick-off date",
    ),
    "two_different_teams": (
        "error",
        "select count(*) from core.match where home_team_id = away_team_id",
        "a team never plays itself",
    ),
    "scores_only_when_finished": (
        "error",
        """
        select count(*) from core.match where (status <> 'finished' and ft_home is not null)
        or (status = 'finished' and ft_home is null)""",
        "finished matches have a score, others do not",
    ),
    "odds_above_one": (
        "error",
        """
        select count(*) from core.odds_snapshot where price_1 <= 1 or price_2 <= 1 or price_3 <= 1""",
        "every decimal price is above 1.0",
    ),
    "overround_in_band": (
        "error",
        """
        select count(*) from core.odds_snapshot where market = '1x2'
        and (1/price_1 + 1/price_2 + 1/price_3) not between 1.0 and 1.25""",
        "1X2 overround between 0% and 25%",
    ),
    "close_before_kickoff": (
        "error",
        """
        select count(*) from core.odds_snapshot o join core.match m using (match_id)
        where o.phase = 'close' and o.taken_at > m.kickoff_utc""",
        "closing prices are taken before kick-off",
    ),
    "unresolved_names": (
        "warning",
        "select count(*) from ops.name_review where resolved_team_id is null",
        "team labels waiting for a person to map them",
    ),
    "round_sizes": (
        "warning",
        """
        select count(*) from (select m.league_id, m.season, m.round, count(*) n from core.match m
        group by 1, 2, 3) r join (select league_id, count(*) t from core.team group by 1) t using (league_id)
        where r.n > t.t / 2""",
        "no round has more matches than half the league's teams",
    ),
    "freshness": (
        "warning",
        """
        select case when max(received_at) is null
        or max(received_at) < (select max(received_at) from staging.raw_pull) - interval '8 days'
        then 1 else 0 end from core.match""",
        "core is within 8 days of the latest raw pull",
    ),
}


def run_all(engine: Engine) -> list[QualityResult]:
    now = datetime.now(UTC)
    results = []
    with engine.begin() as conn:
        for name, (severity, sql, desc) in CHECKS.items():
            bad = int(conn.execute(text(sql)).scalar_one() or 0)
            results.append(QualityResult(name, severity, bad == 0, f"{desc}: {bad} offending"))
        conn.execute(
            insert(quality_result),
            [
                {
                    "checked_at": now,
                    "check_name": r.name,
                    "severity": r.severity,
                    "passed": r.passed,
                    "detail": r.detail,
                }
                for r in results
            ],
        )
    return results


def enforce(results: list[QualityResult]) -> None:
    failed = [r for r in results if r.severity == "error" and not r.passed]
    if failed:
        raise QualityError("; ".join(f"{r.name} ({r.detail})" for r in failed))
