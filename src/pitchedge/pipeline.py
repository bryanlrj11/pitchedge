"""The whole pipeline in one process: the demo a reader runs after cloning.

simulate -> provider (in-process) -> collect -> advance one round -> collect again -> ingest -> check
-> features -> train (walk-forward) -> evaluate. Every stage writes a row in `ops.pipeline_run`.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from pitchedge.collect import ApiClient, DbCheckpoint, DbSink, sync
from pitchedge.config import Settings
from pitchedge.db.engine import get_engine, reset
from pitchedge.evaluation import report, walkforward
from pitchedge.features.build import compute_features, load_inputs, write
from pitchedge.ingest import ingest
from pitchedge.ops.run_log import track
from pitchedge.provider import create_app
from pitchedge.provider.faults import FaultConfig
from pitchedge.quality import enforce, run_all
from pitchedge.world import World, simulate
from pitchedge.world.artifacts import write_truth

# A provider on an ordinary bad day: a 429 every 97th request (short Retry-After) and 1% server errors.
DEMO_FAULTS = FaultConfig(rate_limit_every=97, retry_after_s=0.01, error_rate=0.01, seed=1)


@dataclass
class DemoReport:
    requests_first: int = 0
    requests_second: int = 0
    retries: int = 0
    rate_limited: int = 0
    matches: int = 0
    predictions: int = 0
    quality_errors: int = 0
    pooled_rps: dict[str, float] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    tuned: dict[str, dict[int, dict[str, Any]]] = field(default_factory=dict)


def test_seasons(world: World) -> tuple[int, ...]:
    return tuple(range(3, world.n_seasons + 1))


def collect_once(engine: Engine, api: ApiClient) -> int:
    before: dict[str, int] = asdict(api.stats)  # the client keeps running totals; log only this run's share
    with track(engine, "collect") as run:
        rep = sync(api, DbSink(engine), DbCheckpoint(engine))
        run.rows_in, run.rows_out = len(rep.listed_ids), rep.requests
        run.detail = {
            "fixtures_fetched": rep.fixtures_fetched,
            "not_found": rep.not_found,
            **{k: v - before[k] for k, v in asdict(api.stats).items() if k != "requests"},
        }
    return api.stats.requests - before["requests"]


def run_demo(settings: Settings, small: bool) -> DemoReport:
    if not settings.database_url:
        raise SystemExit("set PITCHEDGE_DATABASE_URL (see README quick start)")
    out, t = DemoReport(), time.monotonic()

    def lap(name: str) -> None:
        nonlocal t
        now = time.monotonic()
        out.seconds[name] = round(now - t, 2)
        t = now

    reset(settings.database_url)
    engine = get_engine(settings.database_url)
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    with track(engine, "simulate") as run:
        world = simulate(seed=settings.seed, small=small)
        run.rows_out = len(world.fixtures)
        run.detail = {"seed": settings.seed, "small": small, "now": str(world.now)}
        write_truth(world, settings.artifacts_dir / "truth.parquet")
    lap("simulate")

    # One TestClient session for the whole run: outside a `with` block it starts an event loop per request.
    with TestClient(create_app(world, DEMO_FAULTS), base_url="http://provider") as http:
        api = ApiClient("http://provider", client=http, max_rps=1e6, seed=settings.seed)
        out.requests_first = collect_once(engine, api)
        with track(engine, "advance") as run:
            world.advance(1)
            run.detail = {"now": str(world.now)}
        out.requests_second = collect_once(engine, api)
    out.retries, out.rate_limited = api.stats.retries, api.stats.rate_limited
    lap("collect")

    with track(engine, "ingest") as run:
        ing = ingest(engine)
        run.rows_in, run.rows_out = ing.rows_in, ing.matches_upserted
        run.detail = {k: v for k, v in asdict(ing).items() if isinstance(v, int | float)}
    with track(engine, "check") as run:
        results = run_all(engine)
        out.quality_errors = sum(r.severity == "error" and not r.passed for r in results)
        run.rows_out = len(results)
        enforce(results)
    lap("ingest+check")

    with track(engine, "features") as run:
        feats = compute_features(*load_inputs(engine))
        out.matches = run.rows_out = write(engine, feats)
    lap("features")
    with track(engine, "train") as run:
        trials = walkforward.TUNE_TRIALS["small" if small else "full"]
        preds = walkforward.run(
            engine,
            list(walkforward.MODELS),
            test_seasons(world),
            tune_trials=trials,
            seed=settings.seed,
            tuned=out.tuned,
        )
        out.predictions = run.rows_out = len(preds)
        run.detail = {"tuned": out.tuned}
    lap("train")
    with track(engine, "evaluate") as run:
        rep = report.build(engine, truth_path=settings.artifacts_dir / "truth.parquet")
        out.pooled_rps = {k: round(v, 4) for k, v in rep["models"].items()}
        run.rows_out = int(rep.get("rows", 0))
    lap("evaluate")
    (settings.artifacts_dir / "demo_report.json").write_text(json.dumps(asdict(out), indent=2))
    return out
