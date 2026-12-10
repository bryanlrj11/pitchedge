"""Every pipeline stage records a row in `ops.pipeline_run`: start, end, status and row counts."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, insert, update

from pitchedge.db.tables import pipeline_run


@dataclass
class RunHandle:
    run_id: int
    rows_in: int | None = None
    rows_out: int | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@contextmanager
def track(engine: Engine, stage: str) -> Iterator[RunHandle]:
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(pipeline_run)
            .values(stage=stage, started_at=datetime.now(UTC), status="running")
            .returning(pipeline_run.c.run_id)
        ).scalar_one()
    handle = RunHandle(run_id)
    status = "failed"
    try:
        yield handle
        status = "ok"
    except BaseException as exc:
        handle.detail["error"] = f"{type(exc).__name__}: {exc}"[:500]
        raise
    finally:
        with engine.begin() as conn:
            conn.execute(
                update(pipeline_run)
                .where(pipeline_run.c.run_id == run_id)
                .values(
                    ended_at=datetime.now(UTC),
                    status=status,
                    rows_in=handle.rows_in,
                    rows_out=handle.rows_out,
                    detail=handle.detail,
                )
            )
