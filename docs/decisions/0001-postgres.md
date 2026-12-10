# 1. Postgres for everything

**Decision:** one Postgres 16 database, four schemas (`staging`, `core`, `ops`, `ml`), SQLAlchemy Core and
Alembic. No ORM, no separate feature store, no files as the source of truth.

**Why:**
- The pipeline's hard parts are relational: upserts on a natural key, versioned rows, "latest version
  known before time t" reads. Postgres does these with `ON CONFLICT`, indexes and plain SQL.
- `jsonb` keeps every raw provider response as it arrived, so ingest can be re-run from the raw layer.
- Quality checks are SQL queries counting bad rows, readable by anyone who knows SQL.
- Core over ORM: the queries are visible, and nothing loads more than it needs.

**Cost:** tests that touch the database need a running Postgres (they skip with a message when none is
configured; CI provides one). SQLite would be lighter but lacks `jsonb`, schemas and the same upsert rules.
