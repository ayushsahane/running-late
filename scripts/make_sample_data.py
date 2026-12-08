"""
Build a small, realistic fake warehouse for tests, CI and offline development.

  python scripts/make_sample_data.py              -> data/sample.duckdb
  WAREHOUSE=data/sample.duckdb dbt build ...      (CI does this on every push)

Mimics the real feeds: Adelaide gives predicted times only (delays come from its
timetable), Sydney and Melbourne give delays; some trips are cancelled; a few delays are
absurd (to exercise the data-quality checks).
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runninglate.static_gtfs import ensure_tables  # noqa: E402
from runninglate.warehouse import connect, insert_observations  # noqa: E402

CITIES = {
    "adelaide": ("Australia/Adelaide", [("adelaide_all", "mixed")]),
    "sydney": ("Australia/Sydney", [("sydney_trains", "train"), ("sydney_buses", "bus")]),
    "melbourne": ("Australia/Melbourne", [("melbourne_trams", "tram"), ("melbourne_buses", "bus")]),
}
ROUTE_TYPES = {"mixed": [3, 3, 2, 0], "train": [2], "bus": [700], "tram": [0]}


def build(path: Path, days: int = 2, seed: int = 7) -> None:
    rng = random.Random(seed)
    if path.exists():
        path.unlink()
    con = connect(str(path))
    ensure_tables(con)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    obs, runs = [], []

    for city, (tz_name, feeds) in CITIES.items():
        tz = ZoneInfo(tz_name)
        stops = [(f"{city[:3]}S{i}", f"{city.title()} Stop {i}", -34.9 + rng.uniform(-0.1, 0.1),
                  138.6 + rng.uniform(-0.1, 0.1)) for i in range(40)]
        for s in stops:
            con.execute("INSERT INTO raw.gtfs_stops (city, source, stop_id, stop_name, stop_lat, stop_lon) "
                        "VALUES (?, 'sample', ?, ?, ?, ?)", [city, s[0], s[1], str(s[2]), str(s[3])])
        for feed_id, mode in feeds:
            routes = [f"{feed_id}_R{i}" for i in range(6)]
            for i, r in enumerate(routes):
                con.execute("INSERT INTO raw.gtfs_routes (city, source, route_id, route_short_name, route_type) "
                            "VALUES (?, 'sample', ?, ?, ?)", [city, r, f"{i + 1}{feed_id[0].upper()}",
                                                               str(rng.choice(ROUTE_TYPES[mode]))])
            lateness = {r: rng.uniform(-0.5, 4.0) for r in routes}     # some routes are worse than others
            route_stops = {r: rng.sample(stops, 8) for r in routes}     # each route always serves the same stops
            for d in range(days, -1, -1):
                service_day = (now.astimezone(tz) - timedelta(days=d)).date()
                for t in range(30):                                       # 30 trips per feed per day
                    route = routes[t % len(routes)]
                    trip_id = f"{feed_id}-{service_day:%Y%m%d}-{t}"
                    start = datetime.combine(service_day, datetime.min.time(), tz) + timedelta(hours=6 + t * 0.5)
                    trip_stops = route_stops[route]
                    con.execute("INSERT INTO raw.gtfs_trips (city, source, route_id, service_id, trip_id, trip_headsign) "
                                "VALUES (?, 'sample', ?, 'WK', ?, 'City')", [city, route, trip_id])
                    cancelled = rng.random() < 0.03
                    for seq, stop in enumerate(trip_stops, start=1):
                        sched = start + timedelta(minutes=6 * seq)
                        if city == "adelaide":
                            secs = int((sched - datetime.combine(service_day, datetime.min.time(), tz)).total_seconds())
                            hhmmss = f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
                            con.execute("INSERT INTO raw.gtfs_stop_times (city, source, trip_id, arrival_time, "
                                        "departure_time, stop_id, stop_sequence) VALUES (?, 'sample', ?, ?, ?, ?, ?)",
                                        [city, trip_id, hhmmss, hhmmss, stop[0], str(seq)])
                        snap = sched.astimezone(timezone.utc) - timedelta(minutes=rng.randint(1, 5))
                        if snap > now:
                            continue
                        delay = int(rng.gauss(lateness[route] * 60, 90))
                        if rng.random() < 0.003:
                            delay = 99_999                                   # absurd value -> flagged
                        obs.append({
                            "snapshot_ts": snap, "fetched_at": snap + timedelta(seconds=5), "city": city,
                            "feed_id": feed_id, "mode": mode, "trip_id": trip_id, "route_id": route,
                            "direction_id": 0, "start_date": f"{service_day:%Y%m%d}", "start_time": None,
                            "trip_status": "CANCELED" if cancelled else "SCHEDULED", "vehicle_id": None,
                            "stop_id": None if cancelled else stop[0], "stop_sequence": None if cancelled else seq,
                            "stop_status": None, "predicted_ts": None if cancelled else sched + timedelta(seconds=delay),
                            "delay_s": None if (cancelled or city == "adelaide") else delay,
                            "delay_source": "none" if city == "adelaide" else "arrival", "n_stop_updates": 8,
                        })
            for k in range(6 * 24 * days):                                 # a health log every 10 min
                ts = now - timedelta(minutes=10 * k)
                ok = rng.random() > 0.02
                runs.append([f"run{k}", city, feed_id, ts, ts if ok else None, 200 if ok else 503, 50_000, 300.0,
                             100, 90, 80 if ok else 0, False, None if ok else "FeedError: HTTP 503"])

    # one weekday+weekend service, valid around today (the Journey timetable reads it)
    con.execute("INSERT INTO raw.gtfs_calendar VALUES ('adelaide', 'sample', 'WK', '1','1','1','1','1','1','1', ?, ?)",
                [f"{now - timedelta(days=days + 1):%Y%m%d}", f"{now + timedelta(days=60):%Y%m%d}"])
    insert_observations(con, obs)
    con.executemany("INSERT INTO raw.ingest_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", runs)
    con.close()
    print(f"Sample warehouse: {path} ({len(obs)} observations, {len(runs)} health rows)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data" / "sample.duckdb"))
    ap.add_argument("--days", type=int, default=2)
    a = ap.parse_args()
    build(Path(a.out), a.days)
