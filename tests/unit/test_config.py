from __future__ import annotations

import pytest

from pitchedge.config import DEFAULT_ARTIFACTS, load_settings


def test_blank_values_from_env_example_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEED", "PROVIDER_URL", "ARTIFACTS", "DATABASE_URL"):
        monkeypatch.setenv(f"PITCHEDGE_{name}", "")
    s = load_settings()
    assert (s.seed, s.provider_url, s.artifacts_dir, s.database_url) == (
        7,
        "http://127.0.0.1:8200",
        DEFAULT_ARTIFACTS,
        None,
    )
