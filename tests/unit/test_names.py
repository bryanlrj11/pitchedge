from __future__ import annotations

import pytest

from pitchedge.ingest.ids import normalise_id
from pitchedge.ingest.names import normalise, resolve


def test_normalise_variants() -> None:
    assert normalise("Ríver Town FC") == normalise("river town") == normalise("RIVER TOWN") == "river town"
    assert normalise("FC  Cœurville City") == "coeurville city"
    assert normalise("Ashford Ath.") == "ashford ath"


def test_resolve_uses_aliases() -> None:
    aliases = {"ashford united": 101, "ashford utd": 101}
    assert resolve("ASHFORD UTD", aliases) == 101
    assert resolve("Ashfrod United", aliases) is None


def test_float_id_normalised() -> None:
    assert (
        normalise_id(1668) == normalise_id(1668.0) == normalise_id("1668") == normalise_id("1668.0") == 1668
    )
    with pytest.raises(ValueError):
        normalise_id(1668.5)
