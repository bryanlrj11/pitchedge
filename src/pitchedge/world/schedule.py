"""Double round-robin fixture lists (circle method)."""

from __future__ import annotations

import numpy as np


def double_round_robin(team_ids: list[int], rng: np.random.Generator) -> list[list[tuple[int, int]]]:
    """Rounds of (home, away) pairs. Each pair meets twice, once at each ground."""
    teams = [int(t) for t in rng.permutation(team_ids)]
    n = len(teams)
    if n % 2:
        raise ValueError("need an even number of teams")
    first: list[list[tuple[int, int]]] = []
    rot = teams[1:]
    for r in range(n - 1):
        order = [teams[0], *rot]
        pairs = []
        for i in range(n // 2):
            a, b = order[i], order[n - 1 - i]
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        first.append(pairs)
        rot = rot[-1:] + rot[:-1]
    second = [[(b, a) for a, b in rnd] for rnd in first]
    return first + second
