"""
Load static GTFS timetables into the warehouse (skips a city if its timetable is unchanged).

  python scripts/load_static.py --city adelaide
  python scripts/load_static.py                 all cities
  python scripts/load_static.py --force         reload even if unchanged

GitHub Actions runs this weekly.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runninglate.config import cities  # noqa: E402
from runninglate.static_gtfs import load_city  # noqa: E402
from runninglate.warehouse import connect  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", choices=list(cities()))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    con = connect()
    failures = 0
    for city in ([args.city] if args.city else list(cities())):
        print(f"{city}:")
        try:
            print("  " + load_city(con, city, force=args.force))
        except Exception as exc:
            failures += 1
            print(f"  FAILED: {type(exc).__name__}: {exc}")
    con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    from runninglate.warehouse import exit_now
    exit_now(main())
