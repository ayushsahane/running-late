"""The agent's safety guard and flow, with a fake model (no API key or network needed)."""
import json
import os
from pathlib import Path

import duckdb
import pytest

from api.agent import Agent, AgentError, _valid_chart, check_sql, run_sql

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample.duckdb"


@pytest.fixture()
def con():
    c = duckdb.connect()
    c.execute("create table mart_route_league as select 'adelaide' as city, 'G10' as route_name, "
              "91.5 as on_time_pct, true as is_ranked, 120 as events")
    c.execute("create table mart_city_daily as select 'adelaide' as city, 'bus' as mode, "
              "current_date as service_date, 80.0 as on_time_pct")
    c.execute("SET enable_external_access = false")
    yield c
    c.close()


@pytest.mark.parametrize("sql", [
    "select * from mart_route_league",
    "SELECT route_name FROM mart_route_league WHERE is_ranked ORDER BY on_time_pct DESC LIMIT 5;",
    "with best as (select * from mart_route_league) select * from best",
    "select extract(dow from service_date) as dow, avg(on_time_pct) from mart_city_daily group by 1",
    "select 'update' as word from mart_route_league",          # keywords inside strings are fine
])
def test_guard_allows_reads(con, sql):
    check_sql(sql, con)


@pytest.mark.parametrize("sql", [
    "delete from mart_route_league",
    "drop table mart_route_league",
    "select 1; drop table mart_route_league",
    "insert into mart_route_league select * from mart_route_league",
    "select * from read_csv('/etc/passwd')",
    "select * from 'https://example.com/data.parquet'",
    "select * from raw.trip_observations",
    "select * from duckdb_settings()",
    "attach 'md:' as x",
    "copy mart_route_league to 'out.csv'",
    "pragma database_list",
    "select getenv('MOTHERDUCK_TOKEN')",
    "",
])
def test_guard_blocks_everything_else(con, sql):
    with pytest.raises(AgentError):
        check_sql(sql, con)


def test_external_access_is_off_even_if_the_guard_missed_something(con):
    with pytest.raises(AgentError):
        run_sql("select * from read_csv('/etc/hostname')", con)


def test_run_sql_caps_rows(con):
    cols, rows = run_sql("select * from range(1000) t(i)", con)
    assert cols == ["i"] and len(rows) == 201


def test_chart_must_use_real_numeric_columns():
    cols, rows = ["route", "pct"], [["A", 1.0], ["B", 2.0]]
    assert _valid_chart({"type": "bar", "x": "route", "y": ["pct"]}, cols, rows)["type"] == "bar"
    assert _valid_chart({"type": "bar", "x": "route", "y": ["nope"]}, cols, rows)["type"] == "none"
    assert _valid_chart({"type": "bar", "x": "route", "y": ["route"]}, cols, rows)["type"] == "none"


class FakeStore:
    def __init__(self, c):
        self.c = c
        self.con = c

    def cursor(self):
        return self.c.cursor()


def test_agent_retries_after_a_bad_query(con):
    replies = iter([
        json.dumps({"sql": "select * from not_a_table", "chart": {"type": "none"}}),
        json.dumps({"sql": "select route_name, on_time_pct from mart_route_league", "chart":
                    {"type": "bar", "x": "route_name", "y": ["on_time_pct"]}}),
        "G10 was on time 91.5% of the time.",
    ])
    prompts = []

    def fake_llm(prompt, schema=None, **_):
        prompts.append(prompt)
        return next(replies)
    out = Agent(FakeStore(con), llm=fake_llm).ask("Which route is most punctual?")
    assert out["rows"] == [["G10", 91.5]] and "91.5" in out["answer"]
    assert "not_a_table" in prompts[1]                 # the error was fed back for the retry


def test_agent_declines_unanswerable_questions(con):
    fake = lambda prompt, schema=None, **_: json.dumps({"sql": None, "reason": "Fares aren't in this data.",
                                                         "chart": {"type": "none"}})
    out = Agent(FakeStore(con), llm=fake).ask("How much is a ticket?")
    assert out["sql"] is None and "Fares" in out["answer"]


@pytest.mark.skipif(not SAMPLE.exists(), reason="needs the sample warehouse")
def test_ask_endpoint_without_key_explains(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    os.environ["WAREHOUSE"] = str(SAMPLE)
    from fastapi.testclient import TestClient

    from api.main import app
    with TestClient(app) as c:
        r = c.post("/api/ask", json={"question": "Which city is most punctual?"})
        assert r.status_code == 422 and "GEMINI_API_KEY" in r.json()["detail"]
        assert c.post("/api/ask", json={"question": "hi"}).status_code == 422


@pytest.mark.skipif(not SAMPLE.exists(), reason="needs the sample warehouse")
def test_eval_reference_queries_are_valid():
    """Every hand-written answer in the eval set passes the guard and runs."""
    import yaml

    from api.store import Store
    os.environ["WAREHOUSE"] = str(SAMPLE)
    store = Store()
    store.refresh()
    cases = yaml.safe_load((Path(__file__).resolve().parents[1] / "eval" / "questions.yaml").read_text())
    assert len(cases) >= 20 and len({c["id"] for c in cases}) == len(cases)
    cur = store.cursor()
    for case in cases:
        if case["sql"]:
            run_sql(check_sql(case["sql"], cur), cur)
