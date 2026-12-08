# Running Late

**How reliable is public transport in Adelaide, Sydney and Melbourne, really?**

Running Late collects live GTFS-Realtime data from all three cities every 10 minutes, turns it into
a tested warehouse of how late every route actually runs, and answers the question commuters
care about: *which bus do I need to catch to get there on time?*

**Live site:** [running-late.onrender.com](https://running-late.onrender.com) · **Weekly reports:** [reports/](reports/) · **Built by** [Ayush Sahane](https://ayushsahane.vercel.app)

> Hosted on a free plan: if the site has been idle it can take up to a minute to wake up.

## What it does

| Page | What you get |
|---|---|
| **Pulse** | Live map of every running bus, train and tram, coloured by how late it is, plus each city's last 7 days |
| **Journey** | Pick two Adelaide stops and an arrive-by time. It shows the direct routes, how late they usually reach your stop at that hour, and which service to catch to arrive on time 9 days in 10, not just according to the timetable |
| **League** | Most and least punctual routes per city, measured the same way everywhere |
| **Route cards** | On-time rate by hour and day type for any route, and its worst time to rely on it |
| **Compare** | Adelaide vs Sydney vs Melbourne by mode, day and hour |
| **Ask** | Plain-English questions answered by an AI agent that writes SQL, with guardrails, and shows its query |
| **Status** | Feed health, data-quality results and every warehouse build, in public |

## Architecture

```
Adelaide Metro ─┐   cron-job.org ─▶ GitHub Actions                 MotherDuck (DuckDB)
Transport NSW ──┼─▶ collect.py every 10 min ─────────────────▶ raw.trip_observations, raw.ingest_runs
Transport Vic ──┘   load_static.py weekly (timetables) ──────▶ raw.gtfs_*
                    dbt build every 2 h (57 models + tests) ─▶ staging ▶ intermediate ▶ marts
                    weekly_report.py every Monday ──▶ reports/<date>.md (committed)
                                                                       │
                     FastAPI + in-memory DuckDB serving cache ◀────────┘ (re-copied after each build)
                       ├─ React dashboard (Vite, Leaflet, Recharts)
                       └─ /api/ask ─▶ Gemini ─▶ guarded SELECT on the cache only
```

**Design choices**
- **One row per trip per snapshot.** A trip update predicts every remaining stop, but only the next stop is close to reality. Keeping just that one cuts storage about 30× and keeps delays accurate.
- **One definition of "on time" for every city:** between 1 min early and 5 min late. Adelaide's feed has no delays, so they're computed from predicted arrival minus the static timetable.
- **Every fetch is logged** (HTTP status, latency, feed timestamp, error), so outages are measured, not silently missing.
- **Incremental dbt models** reprocess only the last 2 service days; a retention macro keeps storage inside the free tier for good.
- **The website never queries the warehouse per page view.** Summary tables are copied into an in-memory DuckDB, and only after a new dbt build (a one-row check every 15 minutes), so the site is fast and uses almost no warehouse compute.
- **The AI can only read.** It sees column descriptions, not data. Its SQL must be a single SELECT over approved summary tables (checked by DuckDB's parser plus a deny-list). It runs on the cache with external access switched off, a 5 s timeout and a 200-row cap. A bad query gets one retry with the error.

## How Journey works

1. Stops within 300 m of each chosen stop count (both sides of the road).
2. Direct options are the timetable's stopping patterns that call near the start and later near the end.
3. Lateness at the end stop comes from the last 28 days of live data, pooled over that stop and its neighbours on the route at that hour (±1 h). When that's too thin, it falls back to the route's average at that hour, then to the route overall. The page always says which basis it used.
4. The **reliable choice** is the latest service whose scheduled arrival plus its bad-day delay (90th percentile) is still before your arrive-by time.

## Agent accuracy

`eval/questions.yaml` holds 22 questions, each with a hand-written reference query; two of them should be declined.
`python scripts/eval_agent.py` scores the agent against the references and writes [eval/RESULTS.md](eval/RESULTS.md).

## Quality

- **dbt tests** on uniqueness, accepted values, timetable matching (≥95%), computed Adelaide delays (≥90%), suspect delays and timetable freshness
- **pytest** covers feed parsing, warehouse loading, every API endpoint, Journey planning, the SQL guard (blocks writes, file reads, system tables, multiple statements) and the agent's retry flow with a fake model
- **CI** builds a synthetic warehouse, runs dbt and pytest, and builds the web app on every push

## Running it locally

Requires Python 3.13 and Node 22.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd web && npm install && cd ..
```

**Try it with synthetic data** (no keys or accounts needed):

```bash
python scripts/make_sample_data.py
cd transform && WAREHOUSE=../data/sample.duckdb dbt build --profiles-dir . && cd ..
cd web && npm run build && cd ..
WAREHOUSE=data/sample.duckdb uvicorn api.main:app --port 8000
```

**Run against live feeds:** copy `.env.example` to `.env` and fill in the keys below, then
`python scripts/load_static.py`, `python scripts/collect.py` and `dbt build` in `transform/`.

| Variable | Used for |
|---|---|
| `TFNSW_API_KEY` | Transport for NSW Open Data Hub (free account) |
| `VIC_API_KEY` | Transport Victoria Open Data Portal (free account) |
| `MOTHERDUCK_TOKEN` | MotherDuck warehouse; omit to use a local DuckDB file |
| `WAREHOUSE` | `md:running_late` for MotherDuck, or a path to a `.duckdb` file |
| `GEMINI_API_KEY` | The Ask page (Google AI Studio) |

Adelaide Metro's feeds need no key. The GitHub Actions workflows read the same values from repository secrets.

## Data sources and licences

- Adelaide Metro, Department for Infrastructure and Transport, South Australia (CC BY)
- Transport for NSW Open Data Hub (CC BY 4.0)
- Department of Transport and Planning, Victoria, Transport Victoria Open Data Portal (CC BY 4.0)
- Map tiles © OpenStreetMap contributors

Independent portfolio project. Not affiliated with or endorsed by any transport agency.
