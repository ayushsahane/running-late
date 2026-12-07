"""
Quick health + shape check of the collected data (read-only).

  python scripts/profile_data.py

Answers the questions the dbt models depend on: is the schedule firing, which feeds
give delays vs only predicted times, and how well live ids join to the timetables.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runninglate.warehouse import connect  # noqa: E402

QUERIES = {
    "1. Snapshots per hour (last 24 h, Adelaide time) - is the schedule firing?": """
        SELECT strftime(date_trunc('hour', fetched_at AT TIME ZONE 'Australia/Adelaide'), '%a %H:00') AS hour,
               count(DISTINCT run_id) AS runs, sum(rows_written) AS rows,
               sum(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) AS feed_errors
        FROM raw.ingest_runs
        WHERE fetched_at > now() - INTERVAL 24 HOUR
        GROUP BY ALL ORDER BY min(fetched_at)""",
    "2. Totals per feed": """
        SELECT feed_id, count(*) AS obs, count(DISTINCT snapshot_ts) AS snaps,
               round(avg(CASE WHEN delay_s IS NOT NULL THEN 1 ELSE 0 END), 2) AS has_delay,
               round(avg(CASE WHEN predicted_ts IS NOT NULL THEN 1 ELSE 0 END), 2) AS has_pred_time,
               round(avg(CASE WHEN stop_id IS NOT NULL THEN 1 ELSE 0 END), 2) AS has_stop,
               round(avg(CASE WHEN route_id IS NOT NULL THEN 1 ELSE 0 END), 2) AS has_route,
               min(delay_s) AS min_delay, max(delay_s) AS max_delay,
               sum(CASE WHEN trip_status = 'CANCELED' THEN 1 ELSE 0 END) AS cancelled
        FROM raw.trip_observations GROUP BY ALL ORDER BY feed_id""",
    "3. Do live trip ids exist in the timetable? (per feed)": """
        WITH o AS (SELECT DISTINCT city, feed_id, trip_id, route_id FROM raw.trip_observations
                   WHERE snapshot_ts > now() - INTERVAL 6 HOUR)
        SELECT o.feed_id, count(*) AS trips,
               round(avg(CASE WHEN t.trip_id IS NOT NULL THEN 1 ELSE 0 END), 3) AS trip_match,
               round(avg(CASE WHEN r.route_id IS NOT NULL THEN 1 ELSE 0 END), 3) AS route_match
        FROM o
        LEFT JOIN (SELECT DISTINCT city, trip_id FROM raw.gtfs_trips) t ON t.city = o.city AND t.trip_id = o.trip_id
        LEFT JOIN (SELECT DISTINCT city, route_id FROM raw.gtfs_routes) r ON r.city = o.city AND r.route_id = o.route_id
        GROUP BY ALL ORDER BY o.feed_id""",
    "4. Sample ids per feed (live vs timetable)": """
        SELECT feed_id, any_value(trip_id) AS trip_id_example, any_value(route_id) AS route_id_example,
               any_value(stop_id) AS stop_id_example, any_value(start_date) AS start_date_example,
               any_value(start_time) AS start_time_example
        FROM raw.trip_observations GROUP BY ALL ORDER BY feed_id""",
    "5. Timetable samples": """
        SELECT city, any_value(trip_id) AS trip_id_example, any_value(route_id) AS route_id_example,
               count(*) AS trips
        FROM raw.gtfs_trips GROUP BY ALL ORDER BY city""",
    "6. Adelaide stop_times format + live stop match": """
        SELECT (SELECT any_value(arrival_time) FROM raw.gtfs_stop_times WHERE arrival_time > '24') AS after_midnight_example,
               (SELECT any_value(arrival_time) FROM raw.gtfs_stop_times) AS normal_example,
               (SELECT round(avg(CASE WHEN st.trip_id IS NOT NULL THEN 1 ELSE 0 END), 3)
                FROM (SELECT DISTINCT trip_id, stop_id FROM raw.trip_observations
                      WHERE city = 'adelaide' AND stop_id IS NOT NULL
                        AND snapshot_ts > now() - INTERVAL 6 HOUR) o
                LEFT JOIN raw.gtfs_stop_times st
                  ON st.city = 'adelaide' AND st.trip_id = o.trip_id AND st.stop_id = o.stop_id) AS trip_stop_match""",
    "7. Route types per city (mode mapping)": """
        SELECT city, route_type, count(*) AS routes FROM raw.gtfs_routes GROUP BY ALL ORDER BY city, route_type""",
    "8. Storage so far": """
        SELECT (SELECT count(*) FROM raw.trip_observations) AS observations,
               (SELECT count(*) FROM raw.ingest_runs) AS fetch_logs,
               (SELECT min(fetched_at) FROM raw.ingest_runs) AS first_fetch,
               (SELECT max(fetched_at) FROM raw.ingest_runs) AS last_fetch""",
}


def show(con, title: str, sql: str) -> None:
    print(f"\n=== {title}")
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) if rows else len(str(c))
                  for i, c in enumerate(cols)]
        widths = [min(w, 40) for w in widths]
        print("  ".join(str(c)[:40].ljust(w) for c, w in zip(cols, widths)))
        for r in rows:
            print("  ".join(str(v)[:40].ljust(w) for v, w in zip(r, widths)))
    except Exception as exc:
        print(f"  (query failed: {exc})")


def main() -> None:
    con = connect()
    for title, sql in QUERIES.items():
        show(con, title, sql)
    con.close()


if __name__ == "__main__":
    main()
