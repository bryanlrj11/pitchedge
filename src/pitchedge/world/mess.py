"""Decide how the feed will misreport each fixture, at the rates in `WorldParams`."""

from __future__ import annotations

import numpy as np

from pitchedge.world.model import Mess
from pitchedge.world.names import VARIANT_KINDS
from pitchedge.world.params import WorldParams

_ALIAS_WEIGHTS = np.array([0.25, 0.25, 0.2, 0.2, 0.1])  # case, accents, fc, known_alias, typo


def draw_mess(rng: np.random.Generator, params: WorldParams, next_dup_id: int, ft: tuple[int, int]) -> Mess:
    """One fixture's mess. Postponed and cancelled fixtures never get a stale duplicate id."""
    u = rng.random(10)
    cancelled = bool(u[0] < params.cancelled_rate)
    postponed = (not cancelled) and bool(u[1] < params.postponed_rate)
    dup = (not cancelled and not postponed) and bool(u[2] < params.dup_fixture_rate)
    correction = None
    if not cancelled and u[3] < params.correction_rate:
        side = int(rng.integers(2))
        wrong = list(ft)
        wrong[side] += 1 if (wrong[side] == 0 or rng.random() < 0.5) else -1
        correction = (wrong[0], wrong[1])
    alias = None
    if u[4] < params.alias_rate:
        alias = (str(rng.choice(["home", "away"])), str(rng.choice(VARIANT_KINDS, p=_ALIAS_WEIGHTS)))
    return Mess(
        dup_id=next_dup_id if dup else None,
        float_id=bool(u[5] < params.float_id_rate),
        correction=correction,
        postponed=postponed,
        cancelled=cancelled,
        alias=alias,
        missing_stats=(not cancelled) and bool(u[6] < params.missing_stats_rate),
        missing_odds=bool(u[7] < params.missing_odds_rate),
        local_date_only=bool(u[8] < params.local_date_only_rate),
    )
