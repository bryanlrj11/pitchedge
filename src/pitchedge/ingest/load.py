"""Load `staging.raw_pull` into `core`.

Rules:
- Matching: a provider id maps to one match (`core.match_source_id`). A new id is matched on the natural
  key (league, home team, away team, kick-off date in UTC), so duplicate ids collapse into one match.
- Versions: every distinct (match, provider update time) is kept in `core.match_history`; `core.match`
  holds the latest one. An older or stale version never overwrites a newer one.
- Names: labels resolve through normalisation and the alias table; unknown labels go to
  `ops.name_review` and their rows stay unprocessed until resolved.
- Idempotent: re-processing the same raw rows leaves every `core` table unchanged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pitchedge.db.tables import (
    league,
    lineup,
    match,
    match_event,
    match_history,
    match_source_id,
    name_review,
    odds_snapshot,
    player,
    raw_pull,
    team,
    team_alias,
    team_match_stats,
)
from pitchedge.ingest.ids import normalise_id
from pitchedge.ingest.names import normalise

STATUS = {0: "scheduled", 1: "finished", 2: "postponed", 3: "cancelled"}
_PART = re.compile(r"^/v1/fixtures/(\d+)(?:/(lineups|events|stats|odds))?$")
_TEAMS = re.compile(r"^/v1/competitions/(\d+)/teams$")


@dataclass
class IngestReport:
    rows_in: int = 0
    matches_upserted: int = 0
    versions_added: int = 0
    unresolved_names: int = 0
    stray_rows_skipped: int = 0
    held_rows: int = 0
    by_endpoint: dict[str, int] = field(default_factory=dict)


@dataclass
class _Cache:
    aliases: dict[int, dict[str, int]]  # league -> normalised label -> team id
    source: dict[int, int]  # provider id -> match id
    natural: dict[tuple[int, int, int, Any], int]  # natural key -> match id
    latest: dict[int, datetime]  # match id -> provider update time of the core row


def _load_cache(conn: Connection) -> _Cache:
    aliases: dict[int, dict[str, int]] = {}
    for lg, alias, tid in conn.execute(
        select(team_alias.c.league_id, team_alias.c.alias_norm, team_alias.c.team_id)
    ):
        aliases.setdefault(lg, {})[alias] = tid
    for lg, label, tid in conn.execute(
        select(name_review.c.league_id, name_review.c.label, name_review.c.resolved_team_id).where(
            name_review.c.resolved_team_id.is_not(None)
        )
    ):
        aliases.setdefault(lg, {})[normalise(label)] = tid
    source = dict(
        conn.execute(select(match_source_id.c.source_id, match_source_id.c.match_id)).tuples().all()
    )
    natural, latest = {}, {}
    for r in conn.execute(
        select(
            match.c.match_id,
            match.c.league_id,
            match.c.home_team_id,
            match.c.away_team_id,
            match.c.kickoff_date_utc,
            match.c.provider_updated_at,
        )
    ):
        natural[(r.league_id, r.home_team_id, r.away_team_id, r.kickoff_date_utc)] = r.match_id
        latest[r.match_id] = r.provider_updated_at
    return _Cache(aliases, source, natural, latest)


def ingest(engine: Engine, batch_size: int = 1000) -> IngestReport:
    """Process every unprocessed raw row, in arrival order. Returns counts for the run log."""
    report = IngestReport()
    with engine.begin() as conn:
        cache = _load_cache(conn)
    cursor = 0
    while True:
        with engine.begin() as conn:
            rows = conn.execute(
                select(
                    raw_pull.c.pull_id,
                    raw_pull.c.endpoint,
                    raw_pull.c.status,
                    raw_pull.c.payload,
                    raw_pull.c.received_at,
                )
                .where(raw_pull.c.processed_at.is_(None), raw_pull.c.pull_id > cursor)
                .order_by(raw_pull.c.pull_id)
                .limit(batch_size)
            ).fetchall()
            if not rows:
                return report
            done: list[int] = []
            for row in rows:
                report.rows_in += 1
                if _process(conn, cache, row, report):
                    done.append(row.pull_id)
                else:
                    report.held_rows += 1
            conn.execute(
                update(raw_pull).where(raw_pull.c.pull_id.in_(done)).values(processed_at=datetime.now(UTC))
            )
            cursor = rows[-1].pull_id


def _process(conn: Connection, cache: _Cache, row: Any, report: IngestReport) -> bool:
    """Apply one raw row. False = hold it (unprocessed) for a later run."""
    ep, payload = row.endpoint, row.payload
    kind = "other"
    try:
        if row.status != 200 or payload is None:
            kind = "empty"
            return True
        if ep == "/v1/competitions":
            kind = "competitions"
            _upsert_leagues(conn, payload)
            return True
        if m := _TEAMS.match(ep):
            kind = "teams"
            _upsert_teams(conn, cache, int(m.group(1)), payload)
            return True
        if m := _PART.match(ep):
            part = m.group(2) or "detail"
            kind = part
            fid = int(m.group(1))
            if part == "detail":
                return _apply_detail(conn, cache, fid, payload, row.received_at, report)
            match_id = cache.source.get(fid)
            if match_id is None:
                return False  # detail not loaded (e.g. unresolved name): hold
            {"lineups": _apply_lineups, "events": _apply_events, "stats": _apply_stats, "odds": _apply_odds}[
                part
            ](conn, match_id, payload)
            return True
        kind = "list"
        return True  # fixture lists only drive the collector; detail rows are authoritative
    finally:
        report.by_endpoint[kind] = report.by_endpoint.get(kind, 0) + 1


def _upsert(conn: Connection, table: Any, rows: list[dict[str, Any]], keys: list[str]) -> None:
    if not rows:
        return
    stmt = pg_insert(table).values(rows)
    cols = {c: stmt.excluded[c] for c in rows[0] if c not in keys}
    stmt = (
        stmt.on_conflict_do_update(index_elements=keys, set_=cols) if cols else stmt.on_conflict_do_nothing()
    )
    conn.execute(stmt)


def _upsert_leagues(conn: Connection, payload: list[dict[str, Any]]) -> None:
    _upsert(
        conn,
        league,
        [
            {"league_id": c["competition_id"], "name": c["name"], "utc_offset_hours": c["utc_offset_hours"]}
            for c in payload
        ],
        ["league_id"],
    )


def _upsert_teams(conn: Connection, cache: _Cache, league_id: int, payload: list[dict[str, Any]]) -> None:
    _upsert(
        conn,
        team,
        [{"team_id": t["team_id"], "league_id": league_id, "name": t["name"]} for t in payload],
        ["team_id"],
    )
    aliases = {}
    for t in payload:
        for label in (t["name"], *t.get("also_known_as", [])):
            aliases[normalise(label)] = t["team_id"]
    _upsert(
        conn,
        team_alias,
        [{"league_id": league_id, "alias_norm": a, "team_id": tid} for a, tid in aliases.items()],
        ["league_id", "alias_norm"],
    )
    cache.aliases.setdefault(league_id, {}).update(aliases)


def _resolve(conn: Connection, cache: _Cache, league_id: int, label: str, seen: datetime) -> int | None:
    tid = cache.aliases.get(league_id, {}).get(normalise(label))
    if tid is None:
        conn.execute(
            pg_insert(name_review)
            .values(league_id=league_id, label=label, first_seen=seen)
            .on_conflict_do_nothing()
        )
    return tid


def _apply_detail(
    conn: Connection, cache: _Cache, fid: int, rec: dict[str, Any], received: datetime, report: IngestReport
) -> bool:
    if rec.get("sport") != "football":
        report.stray_rows_skipped += 1
        return True
    lg = int(rec["competition_id"])
    home = _resolve(conn, cache, lg, rec["home_side"]["label"], received)
    away = _resolve(conn, cache, lg, rec["away_side"]["label"], received)
    if home is None or away is None:
        report.unresolved_names += 1
        return False
    source = normalise_id(rec["fixture_id"])
    kickoff = datetime.fromtimestamp(int(rec["kickoff_unix"]), UTC)
    updated = datetime.fromtimestamp(int(rec["updated_unix"]), UTC)
    score = rec.get("score") or {}
    ht, ft = score.get("ht") or (None, None), score.get("ft") or (None, None)
    values = {
        "status": STATUS[int(rec["status_code"])],
        "kickoff_utc": kickoff,
        "ht_home": ht[0],
        "ht_away": ht[1],
        "ft_home": ft[0],
        "ft_away": ft[1],
    }

    match_id = cache.source.get(source)
    if match_id is None:
        key = (lg, home, away, kickoff.date())
        match_id = cache.natural.get(key)
        if match_id is None:
            match_id = conn.execute(
                pg_insert(match)
                .values(
                    league_id=lg,
                    season=rec["season"],
                    round=rec["round"],
                    home_team_id=home,
                    away_team_id=away,
                    kickoff_date_utc=kickoff.date(),
                    provider_updated_at=updated,
                    received_at=received,
                    **values,
                )
                .returning(match.c.match_id)
            ).scalar_one()
            cache.natural[key] = match_id
            cache.latest[match_id] = updated
            report.matches_upserted += 1
        conn.execute(
            pg_insert(match_source_id).values(source_id=source, match_id=match_id).on_conflict_do_nothing()
        )
        cache.source[source] = match_id

    added = conn.execute(
        pg_insert(match_history)
        .values(match_id=match_id, received_at=received, provider_updated_at=updated, **values)
        .on_conflict_do_nothing()
        .returning(match_history.c.version_id)
    ).first()
    report.versions_added += added is not None

    if updated > cache.latest[match_id]:
        old_key = next((k for k, v in cache.natural.items() if v == match_id), None)
        conn.execute(
            update(match)
            .where(match.c.match_id == match_id)
            .values(
                kickoff_date_utc=kickoff.date(), provider_updated_at=updated, received_at=received, **values
            )
        )
        if old_key is not None and old_key[3] != kickoff.date():
            del cache.natural[old_key]
            cache.natural[(lg, home, away, kickoff.date())] = match_id
        cache.latest[match_id] = updated
        report.matches_upserted += 1
    return True


def _sides(conn: Connection, match_id: int) -> dict[str, int]:
    row = conn.execute(
        select(match.c.home_team_id, match.c.away_team_id).where(match.c.match_id == match_id)
    ).one()
    return {"home": row.home_team_id, "away": row.away_team_id}


def _apply_lineups(conn: Connection, match_id: int, rec: dict[str, Any]) -> None:
    sides = _sides(conn, match_id)
    players, rows = [], []
    for side, tid in sides.items():
        for starter, group in ((True, "starters"), (False, "bench")):
            for p in rec[side][group]:
                players.append({"player_id": p["player_id"], "team_id": tid, "name": p["name"]})
                rows.append(
                    {"match_id": match_id, "team_id": tid, "player_id": p["player_id"], "is_starter": starter}
                )
    _upsert(conn, player, players, ["player_id"])
    _upsert(conn, lineup, rows, ["match_id", "player_id"])


def _apply_events(conn: Connection, match_id: int, rec: dict[str, Any]) -> None:
    sides = _sides(conn, match_id)
    conn.execute(delete(match_event).where(match_event.c.match_id == match_id))
    rows = [
        {
            "match_id": match_id,
            "seq": i,
            "minute": e["minute"],
            "kind": e["kind"],
            "team_id": sides[e["side"]],
            "player_id": e.get("player_id"),
        }
        for i, e in enumerate(rec["events"])
    ]
    if rows:
        conn.execute(pg_insert(match_event).values(rows))


def _apply_stats(conn: Connection, match_id: int, rec: dict[str, Any]) -> None:
    sides = _sides(conn, match_id)
    _upsert(
        conn,
        team_match_stats,
        [
            {
                "match_id": match_id,
                "team_id": tid,
                "shots": rec[side].get("shots"),
                "shots_on_target": rec[side].get("shots_on_target"),
                "possession": rec[side].get("possession"),
                "corners": rec[side].get("corners"),
            }
            for side, tid in sides.items()
        ],
        ["match_id", "team_id"],
    )


def _apply_odds(conn: Connection, match_id: int, rec: dict[str, Any]) -> None:
    normalise_id(rec["fixture_id"])  # validates float-printed ids
    rows = []
    for q in rec["markets"]:
        prices = list(q["prices"]) + [None] * (3 - len(q["prices"]))
        rows.append(
            {
                "match_id": match_id,
                "market": q["market"],
                "phase": q["phase"],
                "taken_at": datetime.fromtimestamp(int(q["taken_unix"]), UTC),
                "price_1": prices[0],
                "price_2": prices[1],
                "price_3": prices[2],
            }
        )
    _upsert(conn, odds_snapshot, rows, ["match_id", "market", "phase"])
