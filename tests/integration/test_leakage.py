"""Leak tests on the messy small world, loaded through the real pipeline."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import Engine

from pitchedge.features.build import compute_features, load_inputs, write
from pitchedge.world import World

pytestmark = pytest.mark.integration
Loaded = tuple[Engine, World, Callable[[], None]]


def _same(a: pd.Series, b: pd.Series) -> bool:
    return bool(np.allclose(a.astype(float), b.astype(float), equal_nan=True))


def test_truncation(loaded: Loaded) -> None:
    engine, _, _ = loaded
    matches, history = load_inputs(engine)
    full = compute_features(matches, history).set_index("match_id")
    rng = np.random.default_rng(0)
    for mid in rng.choice(matches["match_id"].to_numpy(), size=40, replace=False):
        kick = matches.loc[matches.match_id == mid, "kickoff_utc"].iloc[0]
        cut = compute_features(matches, history[history.known_at < kick]).set_index("match_id")
        assert _same(full.loc[mid], cut.loc[mid]), mid


def test_canary_future_score(loaded: Loaded) -> None:
    engine, _, _ = loaded
    matches, history = load_inputs(engine)
    base = compute_features(matches, history).set_index("match_id")
    finished = history[history.status == "finished"].sort_values("known_at")
    target = finished.iloc[len(finished) // 2]
    changed = history.copy()
    sel = changed.match_id == target.match_id
    changed.loc[sel, ["ft_home", "ft_away"]] = [9, 9]
    after = compute_features(matches, changed).set_index("match_id")
    target_kick = matches.loc[matches.match_id == target.match_id, "kickoff_utc"].iloc[0]
    earlier = matches.loc[matches.kickoff_utc <= target_kick, "match_id"]
    later = matches.loc[matches.kickoff_utc > history.loc[sel, "known_at"].max(), "match_id"]
    assert len(earlier) > 10 and len(later) > 10
    assert all(_same(base.loc[m], after.loc[m]) for m in earlier)
    assert not all(_same(base.loc[m], after.loc[m]) for m in later)  # the canary is actually wired


def test_write_features(loaded: Loaded) -> None:
    engine, _, _ = loaded
    matches, history = load_inputs(engine)
    n = write(engine, compute_features(matches, history))
    assert n == len(matches)
