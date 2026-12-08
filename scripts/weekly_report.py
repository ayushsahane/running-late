"""
Weekly report: how each city did this week vs last week, best and worst routes,
and how healthy the pipeline was. Written to reports/<date>.md and reports/README.md
(latest report + an index). Run every Monday by .github/workflows/weekly-report.yml.

  python scripts/weekly_report.py               # uses WAREHOUSE from .env
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runninglate.warehouse import connect  # noqa: E402

REPORTS = Path(os.getenv("REPORTS_DIR", ROOT / "reports"))
CITIES = {"adelaide": "Adelaide", "sydney": "Sydney", "melbourne": "Melbourne"}
SITE = "https://running-late.onrender.com"


def rows(con, sql, params=None) -> list[dict]:
    res = con.execute(sql, params or [])
    cols = [d[0] for d in res.description]
    return [dict(zip(cols, r)) for r in res.fetchall()]


def fmt_pct(v) -> str:
    return "–" if v is None else f"{v:.1f}%"


def change(now, before) -> str:
    if now is None or before is None:
        return "–"
    d = now - before
    if abs(d) < 0.05:
        return "no change"
    return f"{'▲' if d > 0 else '▼'} {abs(d):.1f} pts"


def build(con, today) -> str:
    week = rows(con, """
        select city,
               sum(events) filter (where service_date >  ?::date - 7) as events_now,
               round(sum(on_time_pct * events) filter (where service_date >  ?::date - 7)
                     / nullif(sum(events) filter (where service_date >  ?::date - 7), 0), 1) as on_time_now,
               round(sum(on_time_pct * events) filter (where service_date <= ?::date - 7)
                     / nullif(sum(events) filter (where service_date <= ?::date - 7), 0), 1) as on_time_before,
               round(sum(p90_delay_min * events) filter (where service_date > ?::date - 7)
                     / nullif(sum(events) filter (where service_date > ?::date - 7), 0), 1) as p90_now
        from marts.mart_city_daily
        where service_date > ?::date - 14 and service_date <= ?::date
        group by city""", [today] * 9)
    by_city = {r["city"]: r for r in week}

    lines = [f"# Running Late weekly report: week to {today:%a %d %b %Y}", "",
             f"Live public transport punctuality for Adelaide, Sydney and Melbourne. Explore it at {SITE}.",
             "On time means between 1 min early and 5 min late. Figures cover the 7 service days to "
             f"{today:%d %b} and compare them with the 7 days before.", "",
             "## Cities", "",
             "| City | On time | vs last week | Bad-day delay (90th pct) | Arrivals observed |",
             "|---|---|---|---|---|"]
    for city, name in CITIES.items():
        r = by_city.get(city, {})
        p90 = "–" if r.get("p90_now") is None else f"{r['p90_now']:+.1f} min"
        lines.append(f"| {name} | {fmt_pct(r.get('on_time_now'))} | {change(r.get('on_time_now'), r.get('on_time_before'))} "
                     f"| {p90} | {int(r.get('events_now') or 0):,} |")

    for city, name in CITIES.items():
        league = rows(con, """
            select route_name, mode, on_time_pct, median_delay_min
            from marts.mart_route_league where city = ? and is_ranked""", [city])
        if not league:
            continue
        best = sorted(league, key=lambda r: (-r["on_time_pct"], r["median_delay_min"]))[:3]
        worst = sorted(league, key=lambda r: (r["on_time_pct"], -r["median_delay_min"]))[:3]
        hour = rows(con, """
            select local_hour, round(sum(median_delay_min * events) / sum(events), 1) as late
            from marts.mart_city_hourly where city = ? and day_type = 'weekday' and events >= 50
            group by local_hour order by late desc limit 1""", [city])

        def label(r):
            return f"{r['route_name']} ({r['mode']}) {fmt_pct(r['on_time_pct'])}"
        lines += ["", f"## {name}", "",
                  "**Most punctual:** " + ", ".join(map(label, best)), "",
                  "**Least punctual:** " + ", ".join(map(label, worst))]
        if hour:
            h = hour[0]["local_hour"]
            lines += ["", f"**Latest hour on weekdays:** {h % 12 or 12} {'am' if h < 12 else 'pm'} "
                          f"(typically {hour[0]['late']:+.1f} min)"]
        lines += ["", f"{len(league)} routes ranked (30+ observed arrivals this week)."]

    feeds = rows(con, """
        select feed_id, count(*) as fetches,
               round(100.0 * count(*) filter (where http_status = 200 and error is null) / count(*), 1) as ok_pct,
               sum(rows_written) as rows
        from raw.ingest_runs where fetched_at > now() - interval 7 day
        group by city, feed_id order by city, feed_id""")
    try:
        builds = rows(con, """
            select count(*) as builds, count(*) filter (where tests_failed = 0) as clean, max(tests) as tests
            from raw.dbt_runs where finished_at > now() - interval 7 day""")
    except duckdb.CatalogException:          # no builds recorded yet
        builds = []
    lines += ["", "## Pipeline health (last 7 days)", "",
              "| Feed | Fetches | Successful | Rows stored |", "|---|---|---|---|"]
    for f in feeds:
        lines.append(f"| {f['feed_id']} | {f['fetches']:,} | {fmt_pct(f['ok_pct'])} | {int(f['rows'] or 0):,} |")
    if builds and builds[0]["builds"]:
        b = builds[0]
        lines += ["", f"Warehouse builds: **{b['clean']} of {b['builds']}** passed all {b['tests']} data tests."]
    lines += ["", f"_Generated automatically on {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC "
                  "by `scripts/weekly_report.py`._", ""]
    return "\n".join(lines)


def write_index(latest: Path) -> None:
    reports = sorted(REPORTS.glob("20*.md"), reverse=True)
    index = latest.read_text().replace("# Running Late weekly report", "# Latest weekly report", 1)
    index += "\n## All reports\n\n" + "\n".join(f"- [{p.stem}]({p.name})" for p in reports) + "\n"
    (REPORTS / "README.md").write_text(index)


def main() -> None:
    # covers service days up to yesterday (Adelaide time), which are complete
    today = (datetime.now(ZoneInfo("Australia/Adelaide")) - timedelta(days=1)).date()
    con = connect()
    try:
        text = build(con, today)
    finally:
        con.close()
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{today:%Y-%m-%d}.md"
    out.write_text(text)
    write_index(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    from runninglate.warehouse import exit_now
    main()
    exit_now(0)
