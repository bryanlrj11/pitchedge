"""Where raw responses land: memory (tests) or `staging.raw_pull` (append-only)."""

from __future__ import annotations

from typing import Protocol

from sqlalchemy import Engine, insert

from pitchedge.collect.client import RawResponse
from pitchedge.db.tables import raw_pull


class RawSink(Protocol):
    def write(self, resp: RawResponse) -> None: ...
    def flush(self) -> None: ...


class MemorySink:
    def __init__(self) -> None:
        self.rows: list[RawResponse] = []

    def write(self, resp: RawResponse) -> None:
        self.rows.append(resp)

    def flush(self) -> None:
        pass


class DbSink:
    """Buffers responses and writes them in one transaction on `flush` (the sync flushes before every
    checkpoint, so nothing the checkpoint counts as done is ever only in memory)."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.buffer: list[dict[str, object]] = []

    def write(self, resp: RawResponse) -> None:
        self.buffer.append(
            {
                "received_at": resp.received_at,
                "endpoint": resp.endpoint,
                "params": resp.params,
                "status": resp.status,
                "payload": resp.payload,
            }
        )

    def flush(self) -> None:
        if self.buffer:
            with self.engine.begin() as conn:
                conn.execute(insert(raw_pull), self.buffer)
            self.buffer = []
