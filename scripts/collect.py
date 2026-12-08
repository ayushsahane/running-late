"""
Collect one snapshot of every live feed and store it.

  python scripts/collect.py --dry-run          fetch + parse only, print a summary (no database)
  python scripts/collect.py                    store in the warehouse (local file by default)
  python scripts/collect.py --city adelaide    one city only

GitHub Actions runs this every 10 minutes with WAREHOUSE=md:running_late.
Exit code is 1 only if EVERY feed failed or the database write failed, so one city's
outage doesn't turn every run red (it shows on the status page instead).
"""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests  # noqa: E402

from runninglate.config import feeds, warehouse_target  # noqa: E402
from runninglate.realtime import collect_feed  # noqa: E402


def summarise(res, written: str) -> str:
    rows = res.rows
    delays = sorted(r["delay_s"] for r in rows if r["delay_s"] is not None)
    median = f"{delays[len(delays) // 2] / 60:+.1f}m" if delays else "-"
    p90 = f"{delays[int(len(delays) * 0.9)] / 60:+.1f}m" if delays else "-"
    late5 = f"{sum(d > 300 for d in delays) / len(delays):.0%}" if delays else "-"
    have_delay = f"{len(delays) / len(rows):.0%}" if rows else "-"
    status = "OK " if not res.error else "ERR"
    line = (f"{status} {res.feed.id:17s} http={res.http_status or '-':<4}{res.n_bytes / 1024:6.0f} KB "
            f"{res.latency_ms:5.0f} ms  trips={res.trip_updates:<5} running={len(rows):<5} "
            f"delay known={have_delay:>4}  median={median:>6}  90th pct={p90:>6}  >5 min late={late5:>4}  "
            f"stored={written}")
    if res.error:
        line += f"\n    -> {res.error}"
    return line


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="fetch and parse only, don't store")
    ap.add_argument("--city", help="adelaide | sydney | melbourne")
    args = ap.parse_args()

    selected = feeds(args.city)
    if not selected:
        print(f"No feeds found for city {args.city!r}")
        return 1
    session = requests.Session()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda f: collect_feed(f, session), selected))

    con = None
    if not args.dry_run:
        from runninglate.warehouse import already_ingested, connect, insert_observations, record_run
        target = warehouse_target()
        print(f"Warehouse: {target if not target.startswith('md:') else target + ' (MotherDuck)'}")
        try:
            con = connect(target)
        except Exception as exc:
            print(f"Could not open the warehouse: {exc}")
            return 1
    run_id = os.getenv("GITHUB_RUN_ID") or uuid.uuid4().hex[:12]

    for res in results:
        written = "dry-run"
        if con is not None:
            skipped = (not res.error) and already_ingested(con, res.feed.id, res.feed_ts)
            n = 0 if (res.error or skipped) else insert_observations(con, res.rows)
            record_run(con, run_id, res, n, skipped)
            written = "duplicate, skipped" if skipped else str(n)
        print(summarise(res, written))

    ok = sum(1 for r in results if not r.error)
    print(f"\n{ok}/{len(results)} feeds OK, {sum(len(r.rows) for r in results)} rows")
    if con is not None:
        con.close()
    return 0 if ok else 1


if __name__ == "__main__":
    from runninglate.warehouse import exit_now
    exit_now(main())
