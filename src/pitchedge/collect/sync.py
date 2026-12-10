"""Incremental, resumable sync of the provider into a raw sink.

Per competition: list fixtures changed since the last high-water mark, then fetch each one's detail,
line-ups, events, stats and odds. Progress is checkpointed after every fixture, so a crashed run resumes
where it stopped; the high-water mark only moves once a competition's list is fully fetched.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pitchedge.collect.client import ApiClient
from pitchedge.collect.sink import RawSink
from pitchedge.db.tables import collector_checkpoint

DETAIL_PARTS = ("", "/lineups", "/events", "/stats", "/odds")
PAGE_SIZE = 200


class Checkpoint(Protocol):
    def load(self) -> dict[str, Any]: ...
    def save(self, state: dict[str, Any]) -> None: ...


class MemoryCheckpoint:
    def __init__(self) -> None:
        self._state: dict[str, Any] = {}

    def load(self) -> dict[str, Any]:
        state: dict[str, Any] = json.loads(json.dumps(self._state))
        return state

    def save(self, state: dict[str, Any]) -> None:
        self._state = json.loads(json.dumps(state))


class FileCheckpoint:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        state: dict[str, Any] = json.loads(self.path.read_text()) if self.path.exists() else {}
        return state

    def save(self, state: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(self.path)


class DbCheckpoint:
    KEY = "provider_sync"

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def load(self) -> dict[str, Any]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(collector_checkpoint.c.state).where(collector_checkpoint.c.key == self.KEY)
            ).first()
        return dict(row[0]) if row else {}

    def save(self, state: dict[str, Any]) -> None:
        stmt = pg_insert(collector_checkpoint).values(key=self.KEY, state=state, updated_at=datetime.now(UTC))
        stmt = stmt.on_conflict_do_update(
            index_elements=[collector_checkpoint.c.key],
            set_={"state": stmt.excluded.state, "updated_at": stmt.excluded.updated_at},
        )
        with self.engine.begin() as conn:
            conn.execute(stmt)


@dataclass
class SyncReport:
    listed_ids: list[int] = field(default_factory=list)
    fixtures_fetched: int = 0
    not_found: int = 0
    requests: int = 0


def sync(
    api: ApiClient,
    sink: RawSink,
    checkpoint: Checkpoint,
    *,
    competitions: list[int] | None = None,
) -> SyncReport:
    report = SyncReport()
    state = checkpoint.load()
    state.setdefault("high_water", {})
    state.setdefault("pending", [])
    start_requests = api.stats.requests

    comps = api.get("/v1/competitions")
    sink.write(comps)
    cids = [int(c["competition_id"]) for c in comps.payload]
    if competitions is not None:
        cids = [c for c in cids if c in competitions]

    for cid in cids:
        if state.get("current") != cid or not state["pending"]:
            teams = api.get(f"/v1/competitions/{cid}/teams")
            sink.write(teams)
            ids, high = _list_changed(api, sink, cid, state["high_water"].get(str(cid)))
            state |= {"current": cid, "pending": ids, "listed": ids, "next_high_water": high}
            sink.flush()
            checkpoint.save(state)
        report.listed_ids += state.get("listed", state["pending"])
        while state["pending"]:
            fid = state["pending"][0]
            for part in DETAIL_PARTS:
                resp = api.get(f"/v1/fixtures/{fid}{part}")
                report.not_found += resp.status == 404
                sink.write(resp)
            report.fixtures_fetched += 1
            state["pending"] = state["pending"][1:]
            sink.flush()
            checkpoint.save(state)
        if state.get("next_high_water") is not None:
            state["high_water"][str(cid)] = state["next_high_water"]
        state |= {"current": None, "listed": [], "next_high_water": None}
        sink.flush()
        checkpoint.save(state)

    sink.flush()
    report.listed_ids = list(dict.fromkeys(report.listed_ids))
    report.requests = api.stats.requests - start_requests
    return report


def _list_changed(api: ApiClient, sink: RawSink, cid: int, since: int | None) -> tuple[list[int], int | None]:
    ids: list[int] = []
    high = since
    page = 1
    while True:
        params: dict[str, Any] = {"page": page, "page_size": PAGE_SIZE}
        if since is not None:
            params["changed_since"] = since
        resp = api.get(f"/v1/competitions/{cid}/fixtures", params)
        sink.write(resp)
        for item in resp.payload["items"]:
            ids.append(int(float(item["fixture_id"])))
            high = max(high or 0, int(item["updated_unix"]))
        if page >= resp.payload["pages"]:
            return list(dict.fromkeys(ids)), high
        page += 1
