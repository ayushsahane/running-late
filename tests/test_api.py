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
