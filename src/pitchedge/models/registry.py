"""Model interface and registry.

Frames carry: match_id, league_id, season, home_team_id, away_team_id, kickoff_utc, the feature columns
(`pitchedge.db.tables.FEATURE_COLUMNS`) and, for training, ft_home and ft_away.
"""

from __future__ import annotations

from collections.abc import Callable

from pitchedge.models.base_rates import BaseRates
from pitchedge.models.dixon_coles import DixonColes
from pitchedge.models.elo_model import EloModel
from pitchedge.models.gbm import LightGbm
from pitchedge.models.grid import GridModel, grids_from_rates
from pitchedge.models.nn import NeuralNet

__all__ = ["MODELS", "GridModel", "grids_from_rates"]


MODELS: dict[str, Callable[[], GridModel]] = {
    "base_rates": BaseRates,
    "elo": EloModel,
    "dixon_coles": DixonColes,
    "lightgbm": LightGbm,
    "neural_net": NeuralNet,
}
