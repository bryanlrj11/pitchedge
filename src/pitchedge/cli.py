"""`pitchedge` command line. Each stage is a subcommand; `demo` runs them all in one process.

Separate-process stages share state through the database and the artifacts directory:
`simulate` saves the world, `provider` serves it, `advance` moves the provider's clock over HTTP,
`collect` pulls from `PITCHEDGE_PROVIDER_URL`, the rest read and write the database.
"""

from __future__ import annotations

import argparse
import json
import pickle
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pitchedge.config import Settings, load_settings

if TYPE_CHECKING:
    from sqlalchemy import Engine

Handler = Callable[[argparse.Namespace, Settings], int]
STAGES = (
    "simulate",
    "provider",
    "advance",
    "collect",
    "ingest",
    "check",
    "features",
    "train",
    "evaluate",
    "serve",
    "demo",
)


def _engine(settings: Settings) -> Engine:
    from pitchedge.db.engine import get_engine, upgrade

    if not settings.database_url:
        raise SystemExit("set PITCHEDGE_DATABASE_URL (see README quick start)")
    upgrade(settings.database_url)
    return get_engine(settings.database_url)


def _world_path(settings: Settings) -> Path:
    return settings.artifacts_dir / "world.pkl"


def _simulate(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.world import simulate
    from pitchedge.world.artifacts import write_truth

    world = simulate(seed=settings.seed, small=args.small)
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    _world_path(settings).write_bytes(pickle.dumps(world))
    write_truth(world, settings.artifacts_dir / "truth.parquet")
    print(f"world saved: {len(world.fixtures)} fixtures, now {world.now}")
    return 0


def _provider(args: argparse.Namespace, settings: Settings) -> int:
    import uvicorn

    from pitchedge.provider import create_app
    from pitchedge.provider.faults import FaultConfig

    world = pickle.loads(_world_path(settings).read_bytes())
    uvicorn.run(
        create_app(world, FaultConfig(rate_limit_every=97, retry_after_s=0.5, error_rate=0.01)),
        host="0.0.0.0",
        port=args.port or 8200,
    )
    return 0


def _advance(args: argparse.Namespace, settings: Settings) -> int:
    import httpx

    r = httpx.post(f"{settings.provider_url}/v1/admin/advance", params={"rounds": args.rounds}, timeout=30)
    r.raise_for_status()
    print(r.json())
    return 0


def _collect(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.collect import ApiClient
    from pitchedge.pipeline import collect_once

    api = ApiClient(settings.provider_url, seed=settings.seed)
    n = collect_once(_engine(settings), api)
    print(json.dumps({"requests": n, **asdict(api.stats)}))
    return 0


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.ingest import ingest
    from pitchedge.ops.run_log import track

    engine = _engine(settings)
    with track(engine, "ingest") as run:
        rep = ingest(engine)
        run.rows_in, run.rows_out = rep.rows_in, rep.matches_upserted
    print(asdict(rep))
    return 0


def _check(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.ops.run_log import track
    from pitchedge.quality import QualityError, enforce, run_all

    engine = _engine(settings)
    try:
        with track(
            engine, "check"
        ) as run:  # the gate's QualityError passes through, so the run logs 'failed'
            results = run_all(engine)
            run.rows_out = len(results)
            for r in results:
                print(f"{'ok  ' if r.passed else 'FAIL'} {r.severity:7} {r.name}: {r.detail}")
            enforce(results)
    except QualityError:
        return 1
    return 0


def _features(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.features.build import compute_features, load_inputs, write
    from pitchedge.ops.run_log import track

    engine = _engine(settings)
    with track(engine, "features") as run:
        run.rows_out = write(engine, compute_features(*load_inputs(engine)))
    print(f"features: {run.rows_out} matches")
    return 0


def _train(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.evaluation import walkforward
    from pitchedge.ops.run_log import track

    engine = _engine(settings)
    seasons = (3, 4) if args.small else (3, 4, 5, 6)
    trials = walkforward.TUNE_TRIALS["small" if args.small else "full"]
    tuned: dict[str, dict[int, dict[str, Any]]] = {}
    with track(engine, "train") as run:
        preds = walkforward.run(
            engine, list(walkforward.MODELS), seasons, tune_trials=trials, seed=settings.seed, tuned=tuned
        )
        run.rows_out, run.detail = len(preds), {"tuned": tuned}
    print(f"predictions: {run.rows_out}")
    return 0


def _evaluate(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.evaluation import report
    from pitchedge.ops.run_log import track

    engine = _engine(settings)
    with track(engine, "evaluate") as run:
        rep = report.build(engine, truth_path=settings.artifacts_dir / "truth.parquet")
        run.rows_out = int(rep.get("rows", 0))
    print(json.dumps(rep["models"], indent=2))
    return 0


def _serve(args: argparse.Namespace, settings: Settings) -> int:
    import uvicorn

    from pitchedge.api import create_api

    uvicorn.run(create_api(_engine(settings)), host="0.0.0.0", port=args.port or 8100)
    return 0


def _demo(args: argparse.Namespace, settings: Settings) -> int:
    from pitchedge.pipeline import run_demo

    rep = run_demo(settings, small=args.small)
    print(json.dumps(asdict(rep)))
    return 0


HANDLERS: dict[str, Handler] = {
    "simulate": _simulate,
    "provider": _provider,
    "advance": _advance,
    "collect": _collect,
    "ingest": _ingest,
    "check": _check,
    "features": _features,
    "train": _train,
    "evaluate": _evaluate,
    "serve": _serve,
    "demo": _demo,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pitchedge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for stage in STAGES:
        p = sub.add_parser(stage)
        p.add_argument("--small", action="store_true", help="small world (fast, for CI)")
        if stage in ("provider", "serve"):
            p.add_argument("--port", type=int, default=None)
        if stage == "advance":
            p.add_argument("--rounds", type=int, default=1)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return HANDLERS[args.command](args, load_settings())


if __name__ == "__main__":
    raise SystemExit(main())
