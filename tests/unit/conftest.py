"""Shared fixtures for unit tests."""

from __future__ import annotations

import pandas as pd
import pytest
from frames import world_frame


@pytest.fixture(scope="session")
def small_frame() -> pd.DataFrame:
    return world_frame()
