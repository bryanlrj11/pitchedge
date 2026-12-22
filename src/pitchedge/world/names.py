"""Fictional names for leagues, teams and players, and the label variants a messy feed uses."""

from __future__ import annotations

import unicodedata

import numpy as np

LEAGUES = (
    ("Eastern Coast League", 8),
    ("Central Division", 0),
    ("Southern Liga", -3),
)

_PLACE_A = (
    "Ash",
    "Bel",
    "Cor",
    "Dun",
    "Elm",
    "Fen",
    "Gal",
    "Har",
    "Iver",
    "Kes",
    "Lom",
    "Mar",
    "Nor",
    "Oak",
    "Pen",
    "Quar",
    "Rav",
    "Sal",
    "Tor",
    "Vel",
    "Wyn",
    "Yar",
    "Brack",
    "Cold",
    "Glen",
    "Hollow",
    "Kings",
)
_PLACE_B = ("ford", "mouth", "ton", "bridge", "wick", "haven", "field", "port", "dale", "stead", "by", "moor")
_ACCENTED = (
    "Ríoverde",
    "São Lume",
    "Montaña Alta",
    "Cœurville",
    "Sankt Grün",
    "Žalina",
    "Città Nova",
    "Älvby",
    "Puerto Añil",
    "Valdés",
    "Ostrów",
    "Bélair",
)
_KIND = ("United", "City", "Athletic", "Rovers", "Wanderers", "Town", "Albion", "Sporting", "Real")
_FIRST = (
    "Aron",
    "Bram",
    "Cael",
    "Dario",
    "Emil",
    "Farid",
    "Goran",
    "Hugo",
    "Ilya",
    "Jonas",
    "Kofi",
    "Lukas",
    "Mateo",
    "Nils",
    "Oskar",
    "Pavel",
    "Rafa",
    "Sami",
    "Tomas",
    "Uli",
    "Viktor",
    "Yusuf",
    "Zeno",
    "Arlo",
)
_LAST = (
    "Adler",
    "Brandt",
    "Costa",
    "Dahl",
    "Ekwueme",
    "Ferro",
    "Grieve",
    "Halloran",
    "Ivers",
    "Juric",
    "Kowal",
    "Lindqvist",
    "Moreau",
    "Nakata",
    "Okafor",
    "Pires",
    "Quist",
    "Rossi",
    "Sato",
    "Tanaka",
    "Ulloa",
    "Varga",
    "Weller",
    "Yilmaz",
)


def team_names(rng: np.random.Generator, n: int) -> list[str]:
    """`n` unique fictional club names; about one in five carries accents."""
    names: list[str] = []
    accented = list(rng.permutation(_ACCENTED))
    while len(names) < n:
        if accented and rng.random() < 0.2:
            base = str(accented.pop())
        else:
            base = f"{rng.choice(_PLACE_A)}{rng.choice(_PLACE_B)}"
        kind = str(rng.choice(_KIND))
        name = f"{kind} {base}" if kind in ("Real", "Sporting") else f"{base} {kind}"
        if name not in names and not any(name.split()[0] in x for x in names):
            names.append(name)
    return names


def player_name(rng: np.random.Generator) -> str:
    return f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"


def squad_names(rng: np.random.Generator, n: int) -> list[str]:
    """n player names, no two alike (a repeat is redrawn)."""
    names: list[str] = []
    while len(names) < n:
        name = player_name(rng)
        if name not in names:
            names.append(name)
    return names


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).replace(
        "œ", "oe"
    )


def known_alias(name: str) -> str:
    """The short form a club is also known as (served by the provider's team list)."""
    return name.replace("United", "Utd").replace("Athletic", "Ath.").replace("Wanderers", "Wndrs")


VARIANT_KINDS = ("case", "accents", "fc", "known_alias", "typo")


def label_variant(name: str, kind: str) -> str:
    """A messy version of a club name, as a third-party feed might print it."""
    if kind == "case":
        return name.upper()
    if kind == "accents":
        plain = strip_accents(name)
        return plain if plain != name else name.lower()
    if kind == "fc":
        return f"FC {name}" if not name.startswith(("Real", "Sporting")) else f"{name} FC"
    if kind == "known_alias":
        alias = known_alias(name)
        return alias if alias != name else name.upper()
    if kind == "typo":  # not resolvable by rules: goes to the name review queue
        return name[:-2] + name[-1] + name[-2] if len(name) > 4 else name + "x"
    raise ValueError(kind)
