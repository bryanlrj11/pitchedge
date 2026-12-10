"""Engine creation and schema management (Alembic, run programmatically)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

from pitchedge.db.tables import SCHEMAS

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


@lru_cache(maxsize=8)
def get_engine(url: str) -> Engine:
    """One pooled engine per URL."""
    return create_engine(url, pool_pre_ping=True, future=True)


def _alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.attributes["url"] = url
    return cfg


def upgrade(url: str) -> None:
    """Apply every migration up to head."""
    command.upgrade(_alembic_config(url), "head")


def reset(url: str) -> None:
    """Drop all showcase schemas, then rebuild them. For tests and the demo only."""
    with get_engine(url).begin() as conn:
        for schema in SCHEMAS:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        conn.execute(text("DROP TABLE IF EXISTS public.alembic_version"))
    upgrade(url)
