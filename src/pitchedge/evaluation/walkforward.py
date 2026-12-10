"""Walk-forward: for each test season, fit on every earlier season and predict that season's matches."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Engine, delete, insert, select

from pitchedge.db.tables import FEATURE_COLUMNS, features, match, prediction
from pitchedge.markets.grid import btts, one_x_two, over_under
from pitchedge.models.registry import MODELS
from pitchedge.tuning.search import SPACES, tune

__all__ = ["MODELS", "TUNE_TRIALS", "load_frame", "run", "run_frame"]

TUNE_TRIALS = {"small": 3, "full": 10}  # Optuna trials per tuned model per test season


def load_frame(engine: Engine) -> pd.DataFrame:
    cols = [
        match.c.match_id,
        match.c.league_id,
        match.c.season,
        match.c.home_team_id,
        match.c.away_team_id,
        match.c.kickoff_utc,
        match.c.status,
        match.c.ft_home,
        match.c.ft_away,
        *(features.c[c] for c in FEATURE_COLUMNS),
    ]
    q = select(*cols).select_from(match.join(features, features.c.match_id == match.c.match_id))
    with engine.connect() as conn:
        frame = pd.DataFrame(conn.execute(q).mappings().all())
    if frame.empty:
        return frame
    frame["kickoff_utc"] = pd.to_datetime(frame.kickoff_utc, utc=True)
    played = frame.status == "finished"
    frame.loc[~played, ["ft_home", "ft_away"]] = np.nan
    return frame.drop(columns="status").sort_values("kickoff_utc").reset_index(drop=True)


def run_frame(
    frame: pd.DataFrame,
    models: list[str],
    test_seasons: tuple[int, ...] = (3, 4, 5, 6),
    params: dict[str, dict[str, Any]] | None = None,
    tune_trials: int = 0,
    seed: int = 0,
    tuned: dict[str, dict[int, dict[str, Any]]] | None = None,
) -> pd.DataFrame:
    """Predictions for every match of each test season (played or not) from models fitted on the past.

    With `tune_trials` > 0, each model with a search space is tuned per test season on that season's
    training rows only (Optuna, seeded); the tuned settings override `params` and are recorded in `tuned`
    (model -> test season -> settings) when a dict is given.
    """
    params = params or {}
    out = []
    for season in test_seasons:
        train = frame[(frame.season < season) & frame.ft_home.notna()]
        test = frame[frame.season == season]
        if train.empty or test.empty:
            continue
        for name in models:
            chosen = dict(params.get(name, {}))
            if tune_trials > 0 and name in SPACES:
                best = tune(name, train, n_trials=tune_trials, seed=seed)
                chosen.update(best)
                if tuned is not None:
                    tuned.setdefault(name, {})[season] = best
            model = MODELS[name](**chosen)
            model.fit(train)
            grids = model.predict(test)
            p = np.array([one_x_two(g) for g in grids])
            out.append(
                pd.DataFrame(
                    {
                        "model": name,
                        "match_id": test.match_id.to_numpy(),
                        "season": season,
                        "p_home": p[:, 0],
                        "p_draw": p[:, 1],
                        "p_away": p[:, 2],
                        "p_over25": [over_under(g)[0] for g in grids],
                        "p_btts": [btts(g)[0] for g in grids],
                        "grid": list(grids),
                    }
                )
            )
    cols = ["model", "match_id", "season", "p_home", "p_draw", "p_away", "p_over25", "p_btts", "grid"]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=cols)


def run(
    engine: Engine,
    models: list[str],
    test_seasons: tuple[int, ...] = (3, 4, 5, 6),
    params: dict[str, dict[str, Any]] | None = None,
    tune_trials: int = 0,
    seed: int = 0,
    tuned: dict[str, dict[int, dict[str, Any]]] | None = None,
) -> pd.DataFrame:
    preds = run_frame(load_frame(engine), models, test_seasons, params, tune_trials, seed, tuned)
    rows = [
        {
            **{k: r[k] for k in ("model", "season", "p_home", "p_draw", "p_away", "p_over25", "p_btts")},
            "match_id": int(r["match_id"]),
            "grid": np.round(r["grid"], 6).tolist(),
        }
        for r in preds.to_dict("records")
    ]
    with engine.begin() as conn:
        conn.execute(delete(prediction).where(prediction.c.model.in_(models)))
        for i in range(0, len(rows), 2000):
            conn.execute(insert(prediction), rows[i : i + 2000])
    return preds
