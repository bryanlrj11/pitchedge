"""Collector: a polite HTTP client plus an incremental, resumable sync into the raw landing table."""

from pitchedge.collect.client import ApiClient, CollectorStats, ProviderBlocked, ProviderError, RawResponse
from pitchedge.collect.sink import DbSink, MemorySink, RawSink
from pitchedge.collect.sync import (
    Checkpoint,
    DbCheckpoint,
    FileCheckpoint,
    MemoryCheckpoint,
    SyncReport,
    sync,
)

__all__ = [
    "ApiClient",
    "Checkpoint",
    "CollectorStats",
    "DbCheckpoint",
    "DbSink",
    "FileCheckpoint",
    "MemoryCheckpoint",
    "MemorySink",
    "ProviderBlocked",
    "ProviderError",
    "RawResponse",
    "RawSink",
    "SyncReport",
    "sync",
]
