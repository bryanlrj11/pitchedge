"""The truth file: what each fixture's real probabilities were. Only a made-up world can write one."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from pitchedge.world.model import World


def write_truth(world: World, path: Path) -> int:
    rows = [
        {
            "fixture_id": m.fixture_id,
            "dup_id": m.mess.dup_id,
            "p_true_home": m.p_true[0],
            "p_true_draw": m.p_true[1],
            "p_true_away": m.p_true[2],
            "congested": m.congested,
            "planted": world.planted_signal,
        }
        for m in world.fixtures
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(path, index=False)
    return len(rows)
