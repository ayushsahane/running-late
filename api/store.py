"""
Serving cache: copies the small dbt summary tables from the warehouse into an
in-memory DuckDB, so page views and AI questions never spend
MotherDuck compute (and never touch raw data). Live vehicles are read on demand with a
short cache.

Every REFRESH_MINUTES it checks when dbt last finished a build (raw.dbt_runs) and only
copies the tables again when there is a new build: one tiny query instead of a full copy,
which keeps MotherDuck compute low while the site is awake.

WAREHOUSE=md:running_late -> MotherDuck (needs MOTHERDUCK_TOKEN)
WAREHOUSE=<file.duckdb>   -> a local file (development / tests)
"""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

log = logging.getLogger("store")
ROOT = Path(__file__).resolve().parents[1]

# table -> optional filter (keeps memory small on a 512 MB server)
SERVING_TABLES = {
    "mart_city_summary": "",
    "mart_city_daily": "where service_date >= current_date - 60",
    "mart_city_hourly": "",
    "mart_route_daily": "where service_date >= current_date - 35",
    "mart_route_league": "",
    "mart_route_patterns": "",
    "mart_stop_patterns": "",
    "mart_feed_health": "",
    "mart_data_quality": "",
    # Journey (Adelaide timetable + reliability)
    "mart_journey_stops": "",
    "mart_journey_patterns": "",
    "mart_journey_pattern_stops": "",
    "mart_journey_departures": "",
}
OPTIONAL_RAW = {"dbt_runs": "order by finished_at desc limit 30"}


def warehouse_target() -> str:
    return os.getenv("WAREHOUSE", str(ROOT / "data" / "dev.duckdb"))


def _attach(con: duckdb.DuckDBPyConnection, target: str) -> str:
    """Attach the warehouse to an in-memory connection; returns its catalog name."""
    if target.startswith("md:"):
        if not os.getenv("MOTHERDUCK_TOKEN", "").strip():
            raise RuntimeError("WAREHOUSE is MotherDuck but MOTHERDUCK_TOKEN is not set")
        con.execute("ATTACH 'md:'")                # attaches the account's databases by name
        return target[3:] or "running_late"
    con.execute(f"ATTACH '{target}' AS wh (READ_ONLY)")
    return "wh"


class Store:
    def __init__(self, refresh_minutes: float = float(os.getenv("REFRESH_MINUTES", "15")),
                 live_ttl_s: float = float(os.getenv("LIVE_TTL_SECONDS", "120"))):
        self.refresh_minutes = refresh_minutes
        self.live_ttl_s = live_ttl_s
        self.con: duckdb.DuckDBPyConnection | None = None
        self.loaded_at: datetime | None = None
        self.last_error: str | None = None
        self.tables: list[str] = []
        self.version = None                 # finished_at of the dbt build the cache came from
        self._lock = threading.Lock()
        self._live_cache: dict[str, tuple[float, list[dict]]] = {}
        self._stop = threading.Event()

    # ---- loading ------------------------------------------------------------------
    def refresh(self, force: bool = False) -> None:
        target = warehouse_target()
        new = duckdb.connect(":memory:")
        try:
            cat = _attach(new, target)
            try:
                version = new.execute(f"select max(finished_at) from {cat}.raw.dbt_runs").fetchone()[0]
            except duckdb.Error:
                version = None                      # no build log (local/dev): always copy
            if not force and self.con is not None and version is not None and version == self.version:
                new.close()
                log.info("warehouse unchanged since %s, keeping the cache", version)
                return
            loaded = []
            # copy each table directly (MotherDuck's catalogue listings can lag; a direct
            # read is the reliable test of whether a table exists)
            for schema, tables in (("marts", SERVING_TABLES), ("raw", OPTIONAL_RAW)):
                for table, extra in tables.items():
                    try:
                        new.execute(f"create table {table} as select * from {cat}.{schema}.{table} {extra}")
                        loaded.append(table)
                    except duckdb.CatalogException:
                        log.info("not in the warehouse yet: %s.%s", schema, table)
            for (name,) in new.execute("select database_name from duckdb_databases() "
                                       "where not internal and database_name <> 'memory'").fetchall():
                try:                                    # serve only the copies, never the warehouse
                    new.execute(f'DETACH "{name}"')
                except duckdb.Error:
                    pass
            if not loaded:
                raise RuntimeError("no dbt tables found - run the transform first")
            # the cache only ever needs its own tables: no files, no network, no settings changes
            new.execute("SET enable_external_access = false")
            new.execute("SET lock_configuration = true")
        except Exception as exc:
            new.close()
            self.last_error = f"{type(exc).__name__}: {exc}"[:300]
            log.warning("refresh failed: %s", self.last_error)
            if self.con is None:
                raise
            return
        with self._lock:
            old, self.con = self.con, new
            self.tables, self.loaded_at, self.last_error = loaded, datetime.now(timezone.utc), None
            self.version = version
        if old is not None:
            old.close()
        log.info("serving cache refreshed: %s", ", ".join(loaded))

    def start_background_refresh(self) -> None:
        def loop():
            while not self._stop.wait(self.refresh_minutes * 60):
                try:
                    self.refresh()
                except Exception:          # keep serving the previous copy
                    pass
        threading.Thread(target=loop, daemon=True, name="store-refresh").start()

    def stop(self) -> None:
        self._stop.set()

    # ---- queries ------------------------------------------------------------------
    def cursor(self) -> duckdb.DuckDBPyConnection:
        with self._lock:
            if self.con is None:
                raise RuntimeError("serving cache not loaded")
            return self.con.cursor()

    def query(self, sql: str, params: list | None = None) -> list[dict]:
        cur = self.cursor()
        try:
            res = cur.execute(sql, params or [])
            cols = [d[0] for d in res.description]
            return [dict(zip(cols, row)) for row in res.fetchall()]
        finally:
            cur.close()

    def has(self, table: str) -> bool:
        return table in self.tables

    def live(self, city: str) -> list[dict]:
        """Latest running trips in a city (fresh from the warehouse, cached briefly)."""
        hit = self._live_cache.get(city)
        if hit and time.monotonic() - hit[0] < self.live_ttl_s:
            return hit[1]
        con = duckdb.connect(":memory:")
        try:
            cat = _attach(con, warehouse_target())
            res = con.execute(
                "select route_id, route_name, route_color, mode, headsign, stop_name, lat, lon, "
                f"delay_s, snapshot_ts from {cat}.marts.live_vehicles where city = ? and lat is not null",
                [city])
            cols = [d[0] for d in res.description]
            rows = [dict(zip(cols, r)) for r in res.fetchall()]
        except Exception as exc:
            log.warning("live query failed: %s", exc)
            rows = hit[1] if hit else []
        finally:
            con.close()
        self._live_cache[city] = (time.monotonic(), rows)
        return rows
