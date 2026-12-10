"""Score every stored prediction and the market benchmarks; write `ml.evaluation`.

Rows: per model (and market benchmark) per test season, plus season 0 = all seasons pooled.
Market benchmarks use the provider's opening and closing prices with Shin or multiplicative margin removal.
Everything is scored on one paired set: finished matches that have both opening and closing 1X2 prices, so
model and market rows compare the same matches (matches with missing odds drop out for every row).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Engine, delete, insert, select

from pitchedge.db.tables import evaluation, match, match_source_id, odds_snapshot, prediction
from pitchedge.evaluation.bootstrap import paired_ci
from pitchedge.evaluation.calibration import reliability, slope_intercept
from pitchedge.evaluation.metrics import binary_log_loss, exact_score_ll, log_loss, rps
from pitchedge.evaluation.residual import residual_test
from pitchedge.evaluation.truth import mean_kl
from pitchedge.markets.devig import multiplicative, shin

DEVIG = {"shin": lambda o: shin(o)[0], "mult": multiplicative}
P3 = ["p_home", "p_draw", "p_away"]


def _load(engine: Engine) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    with engine.connect() as conn:
        preds = pd.DataFrame(conn.execute(select(prediction)).mappings().all())
        res = pd.DataFrame(
            conn.execute(
                select(match.c.match_id, match.c.ft_home, match.c.ft_away).where(match.c.status == "finished")
            )
            .mappings()
            .all()
        )
        odds = pd.DataFrame(conn.execute(select(odds_snapshot)).mappings().all())
    return preds, res, odds


def _market_rows(odds: pd.DataFrame, ids: pd.Index) -> dict[str, pd.DataFrame]:
    """Benchmark 'predictions' from market prices, keyed like market_close_shin."""
    out = {}
    for phase in ("open", "close"):
        x = odds[(odds.market == "1x2") & (odds.phase == phase)].set_index("match_id")
        ou = odds[(odds.market == "ou25") & (odds.phase == phase)].set_index("match_id")
        x = x[x.index.isin(ids)]
        for name, fn in DEVIG.items():
            p = np.array([fn([r.price_1, r.price_2, r.price_3]) for r in x.itertuples()]).reshape(-1, 3)
            d = pd.DataFrame(p, columns=P3, index=x.index)
            d["p_over25"] = pd.Series({i: fn([r.price_1, r.price_2])[0] for i, r in ou.iterrows()})
            out[f"market_{phase}_{name}"] = d
    return out


def _row(
    model: str,
    season: int,
    metric: str,
    value: float,
    n: int,
    ci: Any = None,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "model": model,
        "season": season,
        "metric": metric,
        "value": float(value),
        "n": int(n),
        "ci_lo": None if ci is None else ci.lo,
        "ci_hi": None if ci is None else ci.hi,
        "detail": detail or {},
    }


def _score(
    model: str, d: pd.DataFrame, close: pd.DataFrame, truth: pd.DataFrame | None, n_boot: int
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    y = np.where(d.ft_home > d.ft_away, 0, np.where(d.ft_home == d.ft_away, 1, 2))
    probs = d[P3].to_numpy(float)
    groups = [(int(s), d.season.to_numpy() == s) for s in sorted(d.season.unique())] + [
        (0, np.ones(len(d), bool))
    ]
    for season, sel in groups:
        n = int(sel.sum())
        if n == 0:
            continue
        r = rps(probs[sel], y[sel])
        rows.append(_row(model, season, "rps", r.mean(), n))
        rows.append(_row(model, season, "log_loss", log_loss(probs[sel], y[sel]).mean(), n))
        over = d.p_over25.to_numpy(float)[sel]
        ok = ~np.isnan(over)
        if ok.any():
            goals = (d.ft_home + d.ft_away).to_numpy()[sel][ok]
            rows.append(
                _row(
                    model,
                    season,
                    "ou25_log_loss",
                    binary_log_loss(over[ok], goals > 2.5).mean(),
                    int(ok.sum()),
                )
            )
        if "p_btts" in d and d.p_btts.notna().all():
            both = ((d.ft_home > 0) & (d.ft_away > 0)).to_numpy()[sel]
            rows.append(
                _row(
                    model,
                    season,
                    "btts_log_loss",
                    binary_log_loss(d.p_btts.to_numpy(float)[sel], both).mean(),
                    n,
                )
            )
        if "grid" in d and d.grid.notna().all():
            grids = np.stack([np.asarray(g, dtype=float) for g in d.grid.to_numpy()[sel]])
            rows.append(
                _row(
                    model,
                    season,
                    "exact_ll",
                    exact_score_ll(grids, d.ft_home.to_numpy()[sel], d.ft_away.to_numpy()[sel]).mean(),
                    n,
                )
            )
        both_ids = d.match_id.to_numpy()[sel]
        has_close = np.isin(both_ids, close.index)
        if not model.startswith("market_close_shin") and has_close.sum() > 1:
            c = close.loc[both_ids[has_close], P3].to_numpy(float)
            ci = paired_ci(r[has_close], rps(c, y[sel][has_close]), n_boot=n_boot)
            rows.append(_row(model, season, "rps_vs_close", ci.mean, int(has_close.sum()), ci))
        if season == 0:
            intercept, slope = slope_intercept(probs[:, 0], y == 0)
            bins = [b.as_dict() for b in reliability(probs[:, 0], y == 0)]
            rows.append(
                _row(
                    model,
                    0,
                    "calibration_home",
                    slope,
                    n,
                    detail={"slope": slope, "intercept": intercept, "bins": bins},
                )
            )
            if not model.startswith("market_") and has_close.sum() > 1 and d.season[has_close].nunique() > 1:
                ids = both_ids[has_close]
                res = residual_test(
                    close.loc[ids, P3].to_numpy(float),
                    probs[has_close],
                    y[has_close],
                    d.season.to_numpy()[has_close],
                )
                rows.append(
                    _row(
                        model,
                        0,
                        "residual_vs_close",
                        res.delta_ll,
                        res.n,
                        detail={"z": res.z, "verdict": res.verdict},
                    )
                )
        if truth is not None:
            t = truth.reindex(d.match_id.to_numpy()[sel])
            ok = t.notna().all(axis=1).to_numpy()
            if ok.any():
                rows.append(
                    _row(model, season, "kl_truth", mean_kl(t.to_numpy()[ok], probs[sel][ok]), int(ok.sum()))
                )
    return rows


def _truth(engine: Engine, path: Path | None) -> pd.DataFrame | None:
    if path is None or not Path(path).exists():
        return None
    t = pd.read_parquet(path)
    with engine.connect() as conn:
        ids = pd.DataFrame(conn.execute(select(match_source_id)).mappings().all())
    t = t.merge(ids, left_on="fixture_id", right_on="source_id").drop_duplicates("match_id")
    return t.set_index("match_id")[["p_true_home", "p_true_draw", "p_true_away"]]


def build(engine: Engine, truth_path: Path | None = None, n_boot: int = 2000) -> dict[str, Any]:
    preds, res, odds = _load(engine)
    if preds.empty:
        return {"models": {}}
    scored = preds.merge(res, on="match_id")
    ids = pd.Index(scored.match_id.unique())
    markets = _market_rows(odds, ids)
    paired = ids
    for m in markets.values():
        paired = paired.intersection(m.index)
    scored = scored[scored.match_id.isin(paired)]
    markets = {k: m.loc[m.index.isin(paired)] for k, m in markets.items()}
    close = markets["market_close_shin"]
    truth = _truth(engine, truth_path)
    rows: list[dict[str, Any]] = []
    for model, d in scored.groupby("model"):
        rows += _score(str(model), d.reset_index(drop=True), close, truth, n_boot)
    season_of = scored.drop_duplicates("match_id").set_index("match_id")[["season", "ft_home", "ft_away"]]
    for name, m in markets.items():
        d = m.join(season_of, how="inner").reset_index().rename(columns={"index": "match_id"})
        rows += _score(name, d, close, truth, n_boot)
    with engine.begin() as conn:
        conn.execute(delete(evaluation))
        conn.execute(insert(evaluation), rows)
    pooled = {r["model"]: r["value"] for r in rows if r["season"] == 0 and r["metric"] == "rps"}
    return {"models": pooled, "rows": len(rows)}
