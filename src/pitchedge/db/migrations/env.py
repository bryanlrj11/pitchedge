"""Alembic environment: the URL comes from `config.attributes["url"]` or `PITCHEDGE_DATABASE_URL`."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine

from pitchedge.db.tables import metadata

config = context.config
url = config.attributes.get("url") or os.environ["PITCHEDGE_DATABASE_URL"]

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=metadata, include_schemas=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
