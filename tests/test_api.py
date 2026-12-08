"""API tests against the sample warehouse (CI builds it: make_sample_data.py + dbt build)."""
import os
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample.duckdb"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="run make_sample_data.py and dbt build first")


@pytest.fixture(scope="module")
def client():
    os.environ["WAREHOUSE"] = str(SAMPLE)
    os.environ["REFRESH_MINUTES"] = "999"
    from fastapi.testclient import TestClient

    from api.main import app
    with TestClient(app) as c:
        yield c


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and "mart_route_league" in body["tables"]


def test_overview_has_three_cities(client):
    cities = client.get("/api/overview").json()["cities"]
    assert [c["city"] for c in cities] == ["adelaide", "sydney", "melbourne"]
    assert all(0 <= c["all"]["on_time_pct"] <= 100 for c in cities if c["all"])


def test_league_orders_and_validates(client):
    worst = client.get("/api/league?city=adelaide&order=worst").json()["routes"]
    best = client.get("/api/league?city=adelaide&order=best").json()["routes"]
    assert worst[0]["on_time_pct"] <= worst[-1]["on_time_pct"]
    assert best[0]["on_time_pct"] >= best[-1]["on_time_pct"]
    assert client.get("/api/league?city=perth").status_code == 404
    assert client.get("/api/league?city=adelaide&mode=rocket").status_code == 400


def test_route_card(client):
    rid = client.get("/api/league?city=sydney").json()["routes"][0]["route_id"]
    card = client.get(f"/api/route?city=sydney&route_id={rid}").json()
    assert card["summary"]["route_id"] == rid and card["daily"] and card["patterns"]
    assert client.get("/api/route?city=sydney&route_id=nope").status_code == 404


def test_compare_status_live(client):
    assert client.get("/api/compare").json()["summary"]
    status = client.get("/api/status").json()
    assert {f["status"] for f in status["feeds"]} <= {"ok", "degraded", "down"}
    assert client.get("/api/live?city=melbourne").status_code == 200


def test_spa_paths_cannot_escape(client):
    r = client.get("/../../etc/passwd")
    assert r.status_code in (200, 404) and "root:" not in r.text


def _two_stops_on_one_route():
    import duckdb
    con = duckdb.connect(str(SAMPLE), read_only=True)
    try:
        return con.execute("""
            select a.stop_id, b.stop_id from marts.mart_journey_pattern_stops a
            join marts.mart_journey_pattern_stops b on a.pattern_id = b.pattern_id and b.pos = a.pos + 4
            limit 1""").fetchone()
    finally:
        con.close()


def test_journey_stop_search(client):
    hits = client.get("/api/journey/stops?q=Stop 1").json()
    assert hits and all("stop" in h["stop_name"].lower() and "1" in h["stop_name"] for h in hits)
    assert hits[0]["stop_name"].lower().endswith("stop 1") or "stop 1" in hits[0]["stop_name"].lower()
    assert client.get("/api/journey/stops?q=x").json() == []          # too short


def test_journey_plan(client):
    a, b = _two_stops_on_one_route()
    body = client.get(f"/api/journey?from={a}&to={b}&day=weekday&arrive_by=13:00").json()
    assert body["options"] and body["options"][0]["ride_min"] > 0
    plan = body["plan"]
    assert plan["timetable_choice"] is not None
    ok = plan["reliable_choice"]
    if ok:                                    # the reliable bus never leaves after the timetable bus
        assert ok["board"] <= plan["timetable_choice"]["board"] and plan["extra_min"] >= 0
    # going backwards along the route has no direct option
    assert client.get(f"/api/journey?from={b}&to={a}").json()["options"] == []


def test_journey_validation(client):
    a, b = _two_stops_on_one_route()
    assert client.get(f"/api/journey?from={a}&to={a}").status_code == 400
    assert client.get(f"/api/journey?from={a}&to=nope").status_code == 404
    assert client.get(f"/api/journey?from={a}&to={b}&arrive_by=25:00").status_code == 400
    assert client.get(f"/api/journey?from={a}&to={b}&day=holiday").status_code == 422


def test_head_request_on_homepage(client):
    # uptime monitors often use HEAD
    assert client.head("/").status_code in (200, 404)


def test_refresh_skips_when_warehouse_unchanged(tmp_path):
    import shutil

    import duckdb

    from api.store import Store
    db = tmp_path / "wh.duckdb"
    shutil.copy(SAMPLE, db)
    con = duckdb.connect(str(db))
    con.execute("create table raw.dbt_runs (finished_at timestamptz, tests integer)")
    con.execute("insert into raw.dbt_runs values (now(), 1)")
    con.close()
    import os
    os.environ["WAREHOUSE"] = str(db)
    try:
        s = Store()
        s.refresh()
        first = s.con
        s.refresh()                       # same build -> same cache object
        assert s.con is first
        s.refresh(force=True)
        assert s.con is not first
    finally:
        os.environ["WAREHOUSE"] = str(SAMPLE)


def test_journey_search_words_any_order_and_road_names(client):
    # sample stops are "Stop 1 Sample St" style; full road words and any order both match
    hits = client.get("/api/journey/stops?q=Stop 1").json()
    assert hits
    name = hits[0]["stop_name"]
    words = [w for w in name.split() if w.lower() != "stop"]
    reversed_q = " ".join(reversed(words))
    assert any(h["stop_name"] == name for h in client.get(f"/api/journey/stops?q={reversed_q}").json())
