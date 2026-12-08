"""
Record the result of the last `dbt build` (target/run_results.json) in raw.dbt_runs,
so the public status page can show "last warehouse build: N/N checks passed".

  python scripts/record_dbt_run.py transform/target/run_results.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runninglate.warehouse import connect  # noqa: E402


def main(path: str) -> int:
    p = Path(path)
    if not p.exists():
        print(f"No run results at {p} (dbt didn't run)")
        return 0
    data = json.loads(p.read_text())
    results = data.get("results", [])
    tests = [r for r in results if r.get("unique_id", "").startswith("test.")]
    models = [r for r in results if r.get("unique_id", "").startswith(("model.", "seed."))]
    count = lambda rows, *st: sum(1 for r in rows if r.get("status") in st)  # noqa: E731
    failed = [r["unique_id"].split(".")[-1] for r in results if r.get("status") in ("fail", "error")]
    row = [datetime.now(timezone.utc), data.get("elapsed_time"), len(models), count(models, "success"),
           len(tests), count(tests, "pass"), count(tests, "warn"), count(tests, "fail", "error"),
           ",".join(failed)[:1000] or None]
    con = connect()
    con.execute("""CREATE TABLE IF NOT EXISTS raw.dbt_runs (
        finished_at TIMESTAMPTZ, elapsed_s DOUBLE, models INTEGER, models_ok INTEGER,
        tests INTEGER, tests_passed INTEGER, tests_warned INTEGER, tests_failed INTEGER, failures VARCHAR)""")
    con.execute("INSERT INTO raw.dbt_runs VALUES (?,?,?,?,?,?,?,?,?)", row)
    con.close()
    print(f"Recorded dbt run: {row[3]}/{row[2]} models, {row[5]}/{row[4]} tests passed, {row[7]} failed")
    return 0


if __name__ == "__main__":
    from runninglate.warehouse import exit_now
    exit_now(main(sys.argv[1] if len(sys.argv) > 1 else "transform/target/run_results.json"))
