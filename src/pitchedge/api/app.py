"""FastAPI app: read-only views of matches, models and the pipeline. OpenAPI docs at /docs."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from pitchedge.api.routers import matches, meta, models, pipeline


def create_api(engine: Engine) -> FastAPI:
    app = FastAPI(
        title="pitchedge showcase API",
        version="0.1.0",
        description="Read-only API over a made-up football world. No betting features.",
    )
    app.state.engine = engine
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5180", "http://127.0.0.1:5180"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    for r in (meta.router, matches.router, models.router, pipeline.router):
        app.include_router(r)
    return app
