"""The whole small demo, as a user would run it."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.smoke, pytest.mark.integration]
SHOWCASE = Path(__file__).resolve().parents[2]


def test_demo_small_end_to_end(db_url: str, tmp_path: Path) -> None:
    env = {
        **os.environ,
        "PITCHEDGE_DATABASE_URL": db_url,
        "PITCHEDGE_ARTIFACTS": str(tmp_path),
        "PYTHONPATH": str(SHOWCASE / "src"),
    }
    start = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-W", "ignore", "-m", "pitchedge.cli", "demo", "--small"],
        cwd=SHOWCASE,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    elapsed = time.monotonic() - start
    assert proc.returncode == 0, proc.stderr[-3000:]
    assert elapsed < 120, elapsed
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    assert 0 < report["requests_second"] < report["requests_first"]
    assert report["predictions"] > 0 and report["quality_errors"] == 0
    tuned = report["tuned"]  # Optuna ran per test season on training rows only
    assert set(tuned) == {"lightgbm", "neural_net"} and all(tuned[m] for m in tuned)
    assert (tmp_path / "truth.parquet").exists() and (tmp_path / "demo_report.json").exists()
