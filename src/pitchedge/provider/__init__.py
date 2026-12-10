"""A fake third-party sports-data API serving the made-up world, faults included."""

from pitchedge.provider.app import create_app
from pitchedge.provider.faults import FaultConfig

__all__ = ["FaultConfig", "create_app"]
