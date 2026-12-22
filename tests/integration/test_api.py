from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from pitchedge.api import create_api
from pitchedge.evaluation import report, walkforward
from pitchedge.features.build import compute_features, load_inputs, write
from pitchedge.quality import run_all
from pitchedge.world import World
from pitchedge.world.artifacts import write_truth

pytestmark = pytest.mark.integration
Loaded = tuple[Engine, World, Callable[[], None]]


@pytest.fixture(scope="module")
def api(loaded: Loaded, tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    engine, world, _ = loaded
    write(engine, compute_features(*load_inputs(engine)))
    walkforward.run(engine, ["base_rates", "elo", "dixon_coles"], test_seasons=(3, 4))
    truth = tmp_path_factory.mktemp("art") / "truth.parquet"
    write_truth(world, Path(truth))
    report.build(engine, truth_path=truth, n_boot=200)
    run_all(engine)
    with TestClient(create_api(engine)) as client:
        yield client


def test_health(api: TestClient) -> None:
    assert api.get("/health").json() == {"status": "ok", "database": True}


def test_leagues(api: TestClient) -> None:
    leagues = api.get("/leagues").json()
    teams = {lg["league_id"]: lg["teams"] for lg in leagues}
    assert set(teams) == {1, 2, 3} and teams[1] > 0 and teams[3] > 0  # fixture collects leagues 1 and 3 only


def test_matches_filters(api: TestClient) -> None:
    body = api.get("/matches", params={"league": 1, "season": 4, "status": "finished", "limit": 5}).json()
    assert 0 < len(body["items"]) <= 5 and body["total"] >= len(body["items"])
    assert all(m["league_id"] == 1 and m["season"] == 4 and m["status"] == "finished" for m in body["items"])
    first = body["items"][0]
    dated = api.get(
        "/matches", params={"date_from": first["kickoff_utc"][:10], "date_to": first["kickoff_utc"][:10]}
    )
    assert first["match_id"] in {m["match_id"] for m in dated.json()["items"]}
    assert api.get("/matches", params={"limit": 501}).status_code == 422
    upcoming = api.get("/matches", params={"status": "scheduled", "season": 4}).json()["items"]
    assert upcoming and all(m["ft_home"] is None for m in upcoming)


def test_date_filter_ignores_session_timezone(api: TestClient, db_url: str) -> None:
    """Dates are UTC calendar dates whatever the database session's time zone (here UTC+14)."""
    late = next(
        m
        for m in api.get("/matches", params={"season": 4, "limit": 500}).json()["items"]
        if int(m["kickoff_utc"][11:13]) >= 11
    )
    day = late["kickoff_utc"][:10]
    far_east = create_engine(db_url, connect_args={"options": "-c timezone=Pacific/Kiritimati"})
    with TestClient(create_api(far_east)) as client:
        items = client.get("/matches", params={"date_from": day, "date_to": day, "limit": 500}).json()[
            "items"
        ]
    far_east.dispose()
    assert late["match_id"] in {m["match_id"] for m in items}
    assert all(m["kickoff_utc"][:10] == day for m in items)


def test_match_detail_has_grid_and_markets(api: TestClient) -> None:
    mid = api.get("/matches", params={"season": 4, "status": "finished", "limit": 1}).json()["items"][0][
        "match_id"
    ]
    d = api.get(f"/matches/{mid}").json()
    assert len(d["grid"]) == 11 and all(len(r) == 11 for r in d["grid"])
    assert abs(sum(map(sum, d["grid"])) - 1) < 1e-4
    mk = d["markets"]
    assert set(mk) >= {"1x2", "over_under_2.5", "btts", "ah_home_-0.5", "ah_home_+0.5"}
    assert abs(mk["ah_home_-0.5"][0] - mk["1x2"][0]) < 1e-6
    assert set(d["models"]) == {"base_rates", "elo", "dixon_coles"}
    assert "close_shin" in d["market"] and "elo_diff" in d["features"]
    assert d["events"] and d["lineups"]["home"]


def test_unknown_match_404(api: TestClient) -> None:
    assert api.get("/matches/987654321").status_code == 404


def test_models_report_has_ci(api: TestClient) -> None:
    rows = api.get("/models/report").json()["rows"]
    vs_close = [r for r in rows if r["metric"] == "rps_vs_close" and r["season"] == 0]
    assert vs_close and all(r["ci_lo"] <= r["value"] <= r["ci_hi"] for r in vs_close)
    assert any(r["metric"] == "calibration_home" and r["detail"]["bins"] for r in rows)


def test_pipeline_runs_listed(api: TestClient) -> None:
    runs = api.get("/pipeline/runs").json()
    assert isinstance(runs, list)
    q = api.get("/pipeline/quality").json()
    assert {c["check_name"] for c in q["checks"]} >= {"odds_above_one", "freshness"}
    assert isinstance(q["name_review"], list) and q["name_review"]
    assert "collector" in q
