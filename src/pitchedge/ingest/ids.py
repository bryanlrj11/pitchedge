"""Provider ids arrive as 1668, 1668.0 or "1668"; they all mean the same fixture."""

from __future__ import annotations


def normalise_id(value: int | float | str) -> int:
    f = float(value)
    if not f.is_integer():
        raise ValueError(f"not an integral id: {value!r}")
    return int(f)
