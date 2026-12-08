"""
The warehouse: MotherDuck in production, a local DuckDB file in development.

raw schema (append-only, written by the collector and the static loader):
  raw.trip_observations  one row per trip per snapshot (see realtime.py)
  raw.ingest_runs        one row per feed per run: did it work, how big, how fresh
  raw.gtfs_*             static timetable tables, replaced per city when the timetable changes
  raw.static_versions    which static timetable version is loaded for each city
dbt builds everything else from these.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import duckdb
import pyarrow as pa

from .config import warehouse_target

OBS_SCHEMA = pa.schema([
    ("snapshot_ts", pa.timestamp("us", tz="UTC")),
    ("fetched_at", pa.timestamp("us", tz="UTC")),
    ("city", pa.string()), ("feed_id", pa.string()), ("mode", pa.string()),
    ("trip_id", pa.string()), ("route_id", pa.string()), ("direction_id", pa.int32()),
    ("start_date", pa.string()), ("start_time", pa.string()), ("trip_status", pa.string()),
    ("vehicle_id", pa.string()), ("stop_id", pa.string()), ("stop_sequence", pa.int32()),
    ("stop_status", pa.string()), ("predicted_ts", pa.timestamp("us", tz="UTC")),
    ("delay_s", pa.int32()), ("delay_source", pa.string()), ("n_stop_updates", pa.int32()),
])

DDL = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.trip_observations (
    snapshot_ts TIMESTAMPTZ, fetched_at TIMESTAMPTZ, city VARCHAR, feed_id VARCHAR, mode VARCHAR,
    trip_id VARCHAR, route_id VARCHAR, direction_id INTEGER, start_date VARCHAR, start_time VARCHAR,
    trip_status VARCHAR, vehicle_id VARCHAR, stop_id VARCHAR, stop_sequence INTEGER,
    stop_status VARCHAR, predicted_ts TIMESTAMPTZ, delay_s INTEGER, delay_source VARCHAR,
    n_stop_updates INTEGER
);
CREATE TABLE IF NOT EXISTS raw.ingest_runs (
    run_id VARCHAR, city VARCHAR, feed_id VARCHAR, fetched_at TIMESTAMPTZ, feed_ts TIMESTAMPTZ,
    http_status INTEGER, n_bytes BIGINT, latency_ms DOUBLE, entities INTEGER,
    trip_updates INTEGER, rows_written INTEGER, skipped_duplicate BOOLEAN, error VARCHAR
);
CREATE TABLE IF NOT EXISTS raw.static_versions (
    city VARCHAR, version VARCHAR, loaded_at TIMESTAMPTZ, tables_loaded VARCHAR
);
"""


def connect(target: str | None = None) -> duckdb.DuckDBPyConnection:
    target = target or warehouse_target()
    if target.startswith("md:"):
        if not os.getenv("MOTHERDUCK_TOKEN", "").strip():
            raise RuntimeError("WAREHOUSE points at MotherDuck but MOTHERDUCK_TOKEN is not set")
        db = target[3:] or "running_late"
        con = duckdb.connect("md:")
        con.execute(f"CREATE DATABASE IF NOT EXISTS {db}")
        con.execute(f"USE {db}")
    else:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(target)
    con.execute(DDL)
    return con


def already_ingested(con, feed_id: str, feed_ts) -> bool:
    """True if this exact feed snapshot was stored before (the feed hasn't updated)."""
    if feed_ts is None:
        return False
    hit = con.execute(
        "SELECT 1 FROM raw.ingest_runs WHERE feed_id = ? AND feed_ts = ? AND rows_written > 0 LIMIT 1",
        [feed_id, feed_ts]).fetchone()
    return hit is not None


def insert_observations(con, rows: list[dict]) -> int:
    if not rows:
        return 0
    batch = pa.Table.from_pylist(rows, schema=OBS_SCHEMA)  # noqa: F841  (scanned by name below)
    con.execute("INSERT INTO raw.trip_observations SELECT * FROM batch")
    return len(rows)


def record_run(con, run_id: str, res, rows_written: int, skipped: bool) -> None:
    con.execute(
        "INSERT INTO raw.ingest_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [run_id, res.feed.city, res.feed.id, res.fetched_at, res.feed_ts, res.http_status,
         res.n_bytes, res.latency_ms, res.entities, res.trip_updates, rows_written, skipped,
         res.error])


def exit_now(code: int) -> None:
    """Exit without Python's interpreter teardown.

    The MotherDuck extension can crash (segfault) while its background threads are torn
    down at interpreter exit, after all work is done. Everything is already committed and
    the connection closed, so skip the teardown and return the real exit code.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
