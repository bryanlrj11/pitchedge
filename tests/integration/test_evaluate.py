from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import Engine, func, select, text

from pitchedge.db.tables import evaluation, prediction
from pitchedge.evaluation import report, walkforward
from pitchedge.evaluation.metrics import rps
from pitchedge.features.build import compute_features, load_inputs, write
from pitchedge.markets.devig import shin
from pitchedge.world import World
from pitchedge.world.artifacts import write_truth

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit"))
from frames import world_frame

Loaded = tuple[Engine, World, Callable[[], None]]


@pytest.mark.integration
def test_walkforward_and_report(loaded: Loaded, tmp_path: Path) -> None:
    engine, world, _ = loaded
    write(engine, compute_features(*load_inputs(engine)))
    preds = walkforward.run(engine, ["base_rates", "elo"], test_seasons=(3, 4))
    assert set(preds.season) == {3, 4}
    truth = tmp_path / "truth.parquet"
    write_truth(world, truth)
    summary = report.build(engine, truth_path=truth)
    with engine.connect() as conn:
        n_pred = conn.execute(select(func.count()).select_from(prediction)).scalar_one()
        metrics = {r[0] for r in conn.execute(select(evaluation.c.metric).distinct())}
        models = {r[0] for r in conn.execute(select(evaluation.c.model).distinct())}
        kl = conn.execute(text("select count(*) from ml.evaluation where metric = 'kl_truth'")).scalar_one()
    assert n_pred == len(preds)
    assert {
        "rps",
        "log_loss",
        "ou25_log_loss",
        "btts_log_loss",
        "exact_ll",
        "rps_vs_close",
        "calibration_home",
        "residual_vs_close",
    } <= metrics
    assert {"base_rates", "elo", "market_close_shin", "market_open_shin", "market_close_mult"} <= models
    assert kl > 0 and summary["models"]
    with engine.connect() as conn:
        n_by_model = dict(
            conn.execute(
                select(evaluation.c.model, evaluation.c.n).where(
                    evaluation.c.metric == "rps", evaluation.c.season == 0
                )
            ).all()
        )
    # models and market benchmarks are ranked on the same matches (those with both opening and closing prices)
    assert len(set(n_by_model.values())) == 1, n_by_model


@pytest.mark.smoke
def test_close_beats_every_model_on_default_world() -> None:
    frame = world_frame(7, small=False)
    preds = walkforward.run_frame(frame, list(walkforward.MODELS), test_seasons=(3, 4, 5, 6))
    test = frame.set_index("match_id").loc[preds.match_id.unique()].dropna(subset=["close_1"])
    outcome = np.where(test.ft_home > test.ft_away, 0, np.where(test.ft_home == test.ft_away, 1, 2))
    close = np.array([shin([r.close_1, r.close_2, r.close_3])[0] for r in test.itertuples()])
    close_rps = rps(close, outcome).mean()
    for model, d in preds.groupby("model"):
        d = d.set_index("match_id").loc[test.index]
        model_rps = rps(d[["p_home", "p_draw", "p_away"]].to_numpy(), outcome).mean()
        assert close_rps < model_rps, (model, close_rps, model_rps)
