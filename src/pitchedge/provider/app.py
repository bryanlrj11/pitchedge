"""FastAPI app for the fake provider. Everything is served as of the world's simulated clock."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from email.utils import formatdate
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from pitchedge.provider.faults import FaultConfig, FaultInjector
from pitchedge.world.feed import (
    events_record,
    fixture_record,
    lineups_record,
    odds_record,
    stats_record,
    stray_visible,
    teams_record,
)
from pitchedge.world.model import TrueMatch, World


def create_app(world: World, faults: FaultConfig | None = None) -> FastAPI:
    app = FastAPI(title="Fake sports-data provider", version="1")
    injector = FaultInjector(faults or FaultConfig())
    app.state.world = world

    @app.middleware("http")
    async def inject_faults(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not request.url.path.startswith("/v1/admin"):
            fault = injector.check()
            if fault:
                code, headers = fault
                headers = {**headers, "X-Sim-Time": str(int(world.now_dt.timestamp()))}
                return JSONResponse({"error": code}, status_code=code, headers=headers)
        response = await call_next(request)
        response.headers["X-Sim-Time"] = str(int(world.now_dt.timestamp()))
        return response

    def _match(fid: int) -> TrueMatch:
        m = world.fixture(fid)
        if m is None:
            raise HTTPException(404, "unknown fixture")
        return m

    def _found(rec: dict[str, Any] | None) -> dict[str, Any]:
        if rec is None:
            raise HTTPException(404, "not available yet")
        return rec

    @app.get("/v1/clock")
    def clock() -> dict[str, Any]:
        return {
            "season": world.now.season,
            "round": world.now.round,
            "now_unix": int(world.now_dt.timestamp()),
        }

    @app.get("/v1/competitions")
    def competitions() -> list[dict[str, Any]]:
        return [
            {"competition_id": lg.league_id, "name": lg.name, "utc_offset_hours": lg.utc_offset_hours}
            for lg in world.leagues
        ]

    @app.get("/v1/competitions/{cid}/teams")
    def teams(cid: int) -> list[dict[str, Any]]:
        return teams_record(world, cid)

    @app.get("/v1/competitions/{cid}/fixtures")
    def fixtures(
        cid: int,
        season: int | None = None,
        changed_since: int | None = None,
        page: int = Query(1, ge=1),
        page_size: int = Query(100, ge=1, le=500),
    ) -> dict[str, Any]:
        at = world.now_dt
        items: list[dict[str, Any]] = []
        for m in world.fixtures:
            if m.league_id != cid or (season is not None and m.season != season):
                continue
            for sid in (m.fixture_id, m.mess.dup_id):
                if sid is None:
                    continue
                rec = fixture_record(world, m, at, source_id=sid)
                if rec is not None:
                    items.append(rec)
        items += [
            r
            for r in stray_visible(world, at)
            if r["competition_id"] == cid and (season is None or r["season"] == season)
        ]
        if changed_since is not None:
            items = [r for r in items if r["updated_unix"] > changed_since]
        items.sort(key=lambda r: (r["updated_unix"], float(r["fixture_id"])))
        pages = max(1, math.ceil(len(items) / page_size))
        start = (page - 1) * page_size
        return {"items": items[start : start + page_size], "page": page, "pages": pages, "total": len(items)}

    @app.get("/v1/fixtures/{fid}")
    def fixture(fid: int, response: Response) -> dict[str, Any]:
        stray = next((r for r in stray_visible(world, world.now_dt) if r["fixture_id"] == fid), None)
        rec = stray or fixture_record(world, _match(fid), world.now_dt, detail=True, source_id=fid)
        rec = _found(rec)
        response.headers["Last-Modified"] = formatdate(rec["updated_unix"], usegmt=True)
        return rec

    @app.get("/v1/fixtures/{fid}/lineups")
    def lineups(fid: int) -> dict[str, Any]:
        return _found(lineups_record(world, _match(fid), world.now_dt))

    @app.get("/v1/fixtures/{fid}/events")
    def events(fid: int) -> dict[str, Any]:
        return _found(events_record(_match(fid), world.now_dt))

    @app.get("/v1/fixtures/{fid}/stats")
    def stats(fid: int) -> dict[str, Any]:
        return _found(stats_record(_match(fid), world.now_dt))

    @app.get("/v1/fixtures/{fid}/odds")
    def odds(fid: int) -> dict[str, Any]:
        return _found(odds_record(_match(fid), world.now_dt))

    @app.post("/v1/admin/advance")
    def advance(rounds: int = Query(1, ge=1, le=50)) -> dict[str, Any]:
        world.advance(rounds)
        return {"now": {"season": world.now.season, "round": world.now.round}}

    return app
