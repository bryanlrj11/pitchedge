"""Shared fixtures. Integration tests need PITCHEDGE_DATABASE_URL pointing at a throwaway Postgres."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

SKIP_MSG = "set PITCHEDGE_DATABASE_URL to run integration tests (see README quick start)"


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("PITCHEDGE_DATABASE_URL")
    if not url:
        pytest.skip(SKIP_MSG)
    from sqlalchemy import text

    from pitchedge.db.engine import get_engine

    try:
        with get_engine(url).connect() as conn:
            conn.execute(text("select 1"))
    except Exception as exc:
        pytest.skip(f"{SKIP_MSG} (could not connect: {type(exc).__name__})")
    return url


@pytest.fixture()
def fresh_db(db_url: str) -> Iterator[str]:
    from pitchedge.db.engine import reset

    reset(db_url)
    yield db_url
