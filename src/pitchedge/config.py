"""Runtime settings, read from environment variables (see `.env.example`)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ARTIFACTS = Path(__file__).resolve().parents[2] / ".artifacts"


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    provider_url: str = "http://127.0.0.1:8200"
    artifacts_dir: Path = DEFAULT_ARTIFACTS
    seed: int = 7


def load_settings() -> Settings:
    """Build settings from `PITCHEDGE_*` environment variables; unset or blank values take the defaults."""
    env = {k: v.strip() for k, v in os.environ.items() if k.startswith("PITCHEDGE_") and v.strip()}
    return Settings(
        database_url=env.get("PITCHEDGE_DATABASE_URL"),
        provider_url=env.get("PITCHEDGE_PROVIDER_URL", "http://127.0.0.1:8200"),
        artifacts_dir=Path(env.get("PITCHEDGE_ARTIFACTS", str(DEFAULT_ARTIFACTS))),
        seed=int(env.get("PITCHEDGE_SEED", "7")),
    )
