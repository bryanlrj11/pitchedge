"""Team-name resolution: rule-based normalisation plus an alias table; leftovers go to human review."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

_DROP = {"fc", "cf", "afc"}


def normalise(label: str) -> str:
    """Casefold, strip accents and punctuation, drop club-type tokens like 'FC', collapse spaces."""
    s = unicodedata.normalize("NFKD", label.replace("œ", "oe").replace("Œ", "OE"))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(t for t in s.split() if t not in _DROP)


def resolve(label: str, aliases: Mapping[str, int]) -> int | None:
    """Team id for a printed label, or None when no rule or alias matches."""
    return aliases.get(normalise(label))
