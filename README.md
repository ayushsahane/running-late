# Running Late

**How reliable is public transport in Adelaide, Sydney and Melbourne?**

Running Late collects live GTFS-Realtime data from all three cities every 10 minutes, builds a
tested warehouse of how late every route actually runs, and lets anyone ask questions about it
in plain English.

> 🚧 Work in progress. Stage 1 (data collection) is running; the warehouse models, dashboard,
> trip reliability and AI agent are being built next.

## What it will do

- **Reliability league tables:** most and least punctual routes per city, measured the same way everywhere
- **Route report cards:** on-time rate by hour and day for any route
- **Trip reliability (Adelaide):** pick two stops, see how reliable the direct routes have been at that time of day, e.g. *"leave 5 minutes earlier on Mondays"*
- **Ask the data:** a text-to-SQL AI agent with read-only guardrails that shows the exact query behind every answer
- **Pipeline status page:** feed freshness and data-quality test results, in public

## Architecture (stage 1)

```
Adelaide Metro ─┐
Transport NSW ──┼─▶ GitHub Actions (every 10 min) ─▶ MotherDuck raw tables ─▶ dbt models (next)
Transport Vic ──┘    scripts/collect.py               raw.trip_observations
                     scripts/load_static.py (weekly)   raw.ingest_runs (per-feed health)
                                                       raw.gtfs_* (timetables)
```

**Design choices**
- **One row per trip per snapshot.** A trip update predicts every remaining stop, but only the next stop is close to reality. Keeping just that one cuts storage about 30× and keeps the delays accurate.
- **Every fetch is logged** in `raw.ingest_runs` (HTTP status, size, latency, feed timestamp, error), so outages are measured instead of silently missing.
- **Idempotent:** a snapshot whose feed timestamp was already stored is skipped.
- **Fault-isolated:** one city's outage or a bad key never stops the other feeds.

## Run it

See [SETUP_MAC.md](SETUP_MAC.md). Quick check without a database:

```bash
python scripts/collect.py --dry-run
```

## Data sources and licences

- Adelaide Metro – Department for Infrastructure and Transport, South Australia (CC BY)
- Transport for NSW Open Data Hub (CC BY 4.0)
- Department of Transport and Planning, Victoria – Transport Victoria Open Data Portal (CC BY 4.0)

Independent portfolio project. Not affiliated with or endorsed by any transport agency.
