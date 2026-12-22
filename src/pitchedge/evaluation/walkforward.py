"""Walk-forward: for each test season, fit on every earlier season and predict that season's matches.

Models whose inputs are as-of features (Elo, LightGBM, the net) see in-season form through those features,
so one fit per season is enough. Rating models with no such inputs (Dixon-Coles, base rates) would stay
frozen at the season's start, so they are refitted every `REFIT_DAYS` through the test season on every
result known (`known_at`) before the block's first kick-off.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Engine, delete, func, insert, select

from pitchedge.db.tables import FEATURE_COLUMNS, features, match, match_history, prediction
from pitchedge.markets.grid import btts, one_x_two, over_under
from pitchedge.models.registry import MODELS
from pitchedge.tuning.search import SPACES, tune

__all__ = ["MODELS", "REFIT_DAYS", "TUNE_TRIALS", "load_frame", "run", "run_frame"]

TUNE_TRIALS = {"small": 3, "full": 10}  # Optuna trials per tuned model per test season
REFIT_DAYS = 7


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
    known = (
        select(match_history.c.match_id, func.max(match_history.c.provider_updated_at).label("known_at"))
        .where(match_history.c.status == "finished")
        .group_by(match_history.c.match_id)
        .subquery()
    )
    q = select(*cols, known.c.known_at).select_from(
        match.join(features, features.c.match_id == match.c.match_id).outerjoin(
            known, known.c.match_id == match.c.match_id
        )
    )
    with engine.connect() as conn:
        frame = pd.DataFrame(conn.execute(q).mappings().all())
    if frame.empty:
        return frame
    frame["kickoff_utc"] = pd.to_datetime(frame.kickoff_utc, utc=True)
    frame["known_at"] = pd.to_datetime(frame.known_at, utc=True)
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
            for block in _blocks(test) if getattr(MODELS[name], "refit_in_season", False) else [test]:
                fit_rows = train if block is test else _known_before(frame, season, block.kickoff_utc.min())
                model = MODELS[name](**chosen)
                model.fit(fit_rows)
                out.append(_rows(name, season, block, model.predict(block)))
    cols = ["model", "match_id", "season", "p_home", "p_draw", "p_away", "p_over25", "p_btts", "grid"]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=cols)


def _blocks(test: pd.DataFrame) -> list[pd.DataFrame]:
    """The test season cut into REFIT_DAYS windows from its first kick-off."""
    step = ((test.kickoff_utc - test.kickoff_utc.min()) // pd.Timedelta(days=REFIT_DAYS)).to_numpy()
    return [test[step == k] for k in np.unique(step)]


def _known_before(frame: pd.DataFrame, season: int, start: pd.Timestamp) -> pd.DataFrame:
    """Played matches up to this season whose result was known before `start`."""
    if "known_at" not in frame:
        raise ValueError("in-season refits need a known_at column (when each result became known)")
    return frame[(frame.season <= season) & frame.ft_home.notna() & (frame.known_at < start)]


def _rows(name: str, season: int, test: pd.DataFrame, grids: np.ndarray) -> pd.DataFrame:
    p = np.array([one_x_two(g) for g in grids]).reshape(-1, 3)
    return pd.DataFrame(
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
