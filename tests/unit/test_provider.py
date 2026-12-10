"""The fake provider, called in-process through FastAPI's TestClient (no network)."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from pitchedge.provider import FaultConfig, create_app
from pitchedge.world import World, simulate


@pytest.fixture()
def world() -> World:
    return simulate(seed=7, small=True)


def _client(world: World, faults: FaultConfig | None = None) -> httpx.Client:
    app = create_app(world, faults or FaultConfig())
    return TestClient(app, base_url="http://provider")


@pytest.fixture()
def client(world: World) -> Iterator[httpx.Client]:
    with _client(world) as c:
        yield c


def _all_items(client: httpx.Client, cid: int, **params: object) -> list[dict[str, object]]:
    items, page = [], 1
    while True:
        r = client.get(f"/v1/competitions/{cid}/fixtures", params={"page": page, "page_size": 50, **params})
        r.raise_for_status()
        body = r.json()
        items += body["items"]
        if page >= body["pages"]:
            return items
        page += 1


def test_competitions_and_teams(client: httpx.Client) -> None:
    comps = client.get("/v1/competitions").json()
    assert [c["competition_id"] for c in comps] == [1, 2, 3]
    teams = client.get("/v1/competitions/1/teams").json()
    assert len(teams) == 8 and all({"team_id", "name", "also_known_as"} <= set(t) for t in teams)


def test_paging_covers_all_fixtures(client: httpx.Client, world: World) -> None:
    items = _all_items(client, 1)
    football = [i for i in items if i["sport"] == "football"]
    main_ids = {m.fixture_id for m in world.fixtures if m.league_id == 1}
    dup_ids = {m.mess.dup_id for m in world.fixtures if m.league_id == 1 and m.mess.dup_id}
    assert {int(i["fixture_id"]) for i in football} == main_ids | dup_ids  # type: ignore[call-overload]


def test_changed_since_filters(client: httpx.Client) -> None:
    items = _all_items(client, 1)
    cut = sorted(int(i["updated_unix"]) for i in items)[len(items) // 2]  # type: ignore[call-overload]
    later = _all_items(client, 1, changed_since=cut)
    assert later and all(int(i["updated_unix"]) > cut for i in later)  # type: ignore[call-overload]
    assert len(later) < len(items)


def test_detail_and_last_modified(client: httpx.Client, world: World) -> None:
    m = next(f for f in world.fixtures if f.season == 4 and f.round == 1 and not f.mess.cancelled)
    r = client.get(f"/v1/fixtures/{m.fixture_id}")
    assert r.status_code == 200 and "last-modified" in r.headers
    body = r.json()
    assert isinstance(body["fixture_id"], int) and "kickoff_unix" in body
    for part in ("lineups", "events", "odds"):
        assert client.get(f"/v1/fixtures/{m.fixture_id}/{part}").status_code == 200


def test_unknown_fixture_404(client: httpx.Client) -> None:
    assert client.get("/v1/fixtures/1").status_code == 404


def test_rate_limit_returns_429_with_retry_after(world: World) -> None:
    with _client(world, FaultConfig(rate_limit_every=3, retry_after_s=1.5)) as c:
        responses = [c.get("/v1/competitions") for _ in range(6)]
    assert [r.status_code for r in responses] == [200, 200, 429, 200, 200, 429]
    assert responses[2].headers["retry-after"] == "1.5"


def test_block_after_returns_403(world: World) -> None:
    with _client(world, FaultConfig(block_after=2)) as c:
        codes = [c.get("/v1/competitions").status_code for _ in range(4)]
    assert codes == [200, 200, 403, 403]


def test_error_rate_injects_5xx(world: World) -> None:
    with _client(world, FaultConfig(error_rate=0.5, seed=1)) as c:
        codes = [c.get("/v1/competitions").status_code for _ in range(40)]
    assert 5 < sum(code >= 500 for code in codes) < 35


def test_future_fixture_has_no_score(client: httpx.Client, world: World) -> None:
    m = next(f for f in world.fixtures if f.season == 4 and f.round == 12)
    body = client.get(f"/v1/fixtures/{m.fixture_id}").json()
    assert body["score"] is None and body["status_code"] in (0, 2, 3)
    assert client.get(f"/v1/fixtures/{m.fixture_id}/events").status_code == 404


def test_advance_reveals_results(client: httpx.Client, world: World) -> None:
    m = next(
        f
        for f in world.fixtures
        if f.season == 4 and f.round == 11 and not f.mess.cancelled and not f.mess.postponed
    )
    assert client.get(f"/v1/fixtures/{m.fixture_id}").json()["score"] is None
    r = client.post("/v1/admin/advance", params={"rounds": 1})
    assert r.json()["now"] == {"season": 4, "round": 11}
    assert client.get(f"/v1/fixtures/{m.fixture_id}").json()["score"] is not None
