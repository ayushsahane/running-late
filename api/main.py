"""
Running Late API.

  uvicorn api.main:app --reload --port 8000        (from the project folder)

Serves pre-built summary tables from an in-memory cache (see store.py) plus the
React dashboard from web/dist.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, JSONResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:                                    # pragma: no cover
    pass

from api import journey  # noqa: E402
from api.agent import Agent, AgentError  # noqa: E402
from api.store import Store  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("api")

ROOT = Path(__file__).resolve().parents[1]
WEB_DIST = ROOT / "web" / "dist"
CITIES = {"adelaide": "Adelaide", "sydney": "Sydney", "melbourne": "Melbourne"}
MODES = {"all", "bus", "train", "metro", "tram", "ferry", "other"}
RATE_PER_MINUTE = int(os.getenv("RATE_PER_MINUTE", "120"))

store = Store()
agent = Agent(store)
ASK_PER_MINUTE = int(os.getenv("ASK_PER_MINUTE", "6"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        store.refresh()
    except Exception as exc:                           # start anyway; /api/health reports it
        log.error("initial load failed: %s", exc)
    store.start_background_refresh()
    yield
    store.stop()


app = FastAPI(title="Running Late", version="1.0.0", lifespan=lifespan,
              description="How reliable is public transport in Adelaide, Sydney and Melbourne?")

# ---- tiny per-IP rate limit --------------------------------------------------------
_hits: dict[str, deque] = defaultdict(deque)
_ask_hits: dict[str, deque] = defaultdict(deque)


def _over_limit(bucket: dict[str, deque], ip: str, per_minute: int) -> bool:
    now, q = time.monotonic(), bucket[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_minute:
        return True
    q.append(now)
    return False


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path != "/api/health":
        ip = (request.headers.get("x-forwarded-for") or request.client.host or "?").split(",")[0].strip()
        if _over_limit(_hits, ip, RATE_PER_MINUTE) or (path == "/api/ask" and _over_limit(_ask_hits, ip, ASK_PER_MINUTE)):
            return JSONResponse({"detail": "Too many requests. Try again in a minute."}, status_code=429)
    return await call_next(request)


# ---- helpers -----------------------------------------------------------------------
def _city(city: str) -> str:
    city = city.lower()
    if city not in CITIES:
        raise HTTPException(404, f"Unknown city '{city}'. Use one of: {', '.join(CITIES)}.")
    return city


def _need(*tables: str) -> None:
    missing = [t for t in tables if not store.has(t)]
    if missing:
        raise HTTPException(503, "The warehouse hasn't built these tables yet: " + ", ".join(missing))


# ---- endpoints ---------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok" if store.con is not None else "loading",
            "cache_loaded_at": store.loaded_at, "tables": store.tables, "last_error": store.last_error}


@app.get("/api/overview")
def overview():
    _need("mart_city_summary", "mart_route_league", "mart_feed_health")
    summary = store.query("select * from mart_city_summary order by city, events desc")
    worst = store.query("""
        select * from (
            select city, route_id, route_name, route_long_name, mode, route_color, on_time_pct,
                   median_delay_min, p90_delay_min, events,
                   row_number() over (partition by city order by on_time_pct, median_delay_min desc) as n
            from mart_route_league where is_ranked) where n <= 3 order by city, n""")
    health_rows = store.query("""
        select city, count(*) as feeds, count(*) filter (where status = 'ok') as feeds_ok,
               max(last_success) as last_success
        from mart_feed_health group by city""")
    by_city = {c: {"city": c, "name": n, "all": None, "modes": [], "worst_routes": [], "feeds": None}
               for c, n in CITIES.items()}
    for r in summary:
        entry = by_city.get(r["city"])
        if entry:
            if r["mode"] == "all":
                entry["all"] = r
            else:
                entry["modes"].append(r)
    for r in worst:
        if r["city"] in by_city:
            by_city[r["city"]]["worst_routes"].append(r)
    for r in health_rows:
        if r["city"] in by_city:
            by_city[r["city"]]["feeds"] = r
    return {"updated_at": store.loaded_at, "cities": list(by_city.values())}


@app.get("/api/league")
def league(city: str, mode: str = "all", order: str = Query("worst", pattern="^(worst|best)$"),
           limit: int = Query(25, ge=1, le=200)):
    _need("mart_route_league")
    city = _city(city)
    if mode not in MODES:
        raise HTTPException(400, f"Unknown mode '{mode}'.")
    mode_sql = "" if mode == "all" else "and mode = ?"
    params = [city] + ([] if mode == "all" else [mode])
    direction = "asc" if order == "worst" else "desc"
    rows = store.query(f"""
        select route_id, route_name, route_long_name, mode, route_color, events, on_time_pct,
               late_pct, early_pct, median_delay_min, p90_delay_min
        from mart_route_league
        where is_ranked and city = ? {mode_sql}
        order by on_time_pct {direction}, median_delay_min {'desc' if order == 'worst' else 'asc'}
        limit {limit}""", params)
    counts = store.query(f"""
        select count(*) filter (where is_ranked) as ranked, count(*) filter (where not is_ranked) as too_few
        from mart_route_league where city = ? {mode_sql}""", params)[0]
    modes = [r["mode"] for r in store.query(
        "select distinct mode from mart_route_league where city = ? and is_ranked order by mode", [city])]
    return {"city": city, "mode": mode, "order": order, "routes": rows, "modes": modes, **counts}


@app.get("/api/routes/search")
def search_routes(city: str, q: str = Query("", max_length=60)):
    _need("mart_route_league")
    city = _city(city)
    like = f"%{q.strip()}%"
    return store.query("""
        select route_id, route_name, route_long_name, mode, route_color, events, on_time_pct
        from mart_route_league
        where city = ? and (route_name ilike ? or coalesce(route_long_name, '') ilike ? or route_id ilike ?)
        order by (route_name ilike ?) desc, events desc limit 20""", [city, like, like, like, q.strip()])


@app.get("/api/route")
def route_card(city: str, route_id: str):
    _need("mart_route_league", "mart_route_daily", "mart_route_patterns")
    city = _city(city)
    summary = store.query("select * from mart_route_league where city = ? and route_id = ?", [city, route_id])
    if not summary:
        raise HTTPException(404, "No recent data for that route.")
    daily = store.query("""
        select service_date, events, on_time_pct, median_delay_min, p90_delay_min, trips_seen,
               trips_reported_cancelled
        from mart_route_daily where city = ? and route_id = ? order by service_date""", [city, route_id])
    patterns = store.query("""
        select day_type, local_hour, events, on_time_pct, median_delay_min, p90_delay_min
        from mart_route_patterns where city = ? and route_id = ? order by day_type, local_hour""",
                           [city, route_id])
    rank = store.query("""
        select count(*) + 1 as better_than_this, (select count(*) from mart_route_league
                                                  where city = ? and is_ranked) as ranked
        from mart_route_league where city = ? and is_ranked and on_time_pct > ?""",
                       [city, city, summary[0]["on_time_pct"]])[0]
    return {"city": city, "summary": summary[0], "daily": daily, "patterns": patterns, "rank": rank}


@app.get("/api/compare")
def compare():
    _need("mart_city_summary", "mart_city_daily", "mart_city_hourly")
    summary = store.query("select * from mart_city_summary order by city, mode")
    daily = store.query("""
        select city, service_date, sum(events) as events,
               round(sum(on_time_pct * events) / nullif(sum(events), 0), 1) as on_time_pct,
               round(sum(median_delay_min * events) / nullif(sum(events), 0), 2) as typical_delay_min
        from mart_city_daily group by city, service_date order by service_date""")
    hourly = store.query("""
        select city, local_hour, sum(events) as events,
               round(sum(on_time_pct * events) / nullif(sum(events), 0), 1) as on_time_pct,
               round(sum(median_delay_min * events) / nullif(sum(events), 0), 2) as typical_delay_min
        from mart_city_hourly where day_type = 'weekday' group by city, local_hour
        order by local_hour""")
    return {"summary": summary, "daily": daily, "weekday_hourly": hourly}


@app.get("/api/status")
def status():
    _need("mart_feed_health")
    feeds = store.query("select * from mart_feed_health order by city, feed_id")
    quality = store.query("""
        select * from mart_data_quality where service_date >= current_date - 2
        order by service_date desc, city, feed_id""") if store.has("mart_data_quality") else []
    runs = store.query("select * from dbt_runs order by finished_at desc limit 10") if store.has("dbt_runs") else []
    return {"feeds": feeds, "quality": quality, "dbt_runs": runs,
            "cache": {"loaded_at": store.loaded_at, "refresh_minutes": store.refresh_minutes,
                      "last_error": store.last_error}}


@app.get("/api/live")
def live(city: str):
    city = _city(city)
    rows = store.live(city)
    return {"city": city, "count": len(rows), "vehicles": rows,
            "snapshot": max((r["snapshot_ts"] for r in rows), default=None)}


# ---- the React app -------------------------------------------------------------------
@app.get("/api/journey/stops")
def journey_stops(q: str = Query("", max_length=60)):
    _need("mart_journey_stops")
    return journey.search_stops(store, q)


@app.get("/api/journey")
def journey_plan(from_stop: str = Query(..., alias="from", max_length=40),
                 to_stop: str = Query(..., alias="to", max_length=40),
                 day: str = Query("weekday", pattern="^(weekday|saturday|sunday)$"),
                 arrive_by: str | None = Query(None, pattern=r"^\d{1,2}:\d{2}$")):
    _need(*journey.JOURNEY_TABLES)
    if from_stop == to_stop:
        raise HTTPException(400, "Pick two different stops.")
    try:
        target = journey.parse_hhmm(arrive_by) if arrive_by else None
    except ValueError:
        raise HTTPException(400, "arrive_by must be a time like 08:45.")
    try:
        return journey.plan(store, from_stop, to_stop, day, target)
    except LookupError as exc:
        raise HTTPException(404, str(exc))


class Question(BaseModel):
    question: str = Field(..., min_length=4, max_length=300)


@app.post("/api/ask")
def ask(q: Question):
    if store.con is None:
        raise HTTPException(503, "The data is still loading. Try again in a minute.")
    try:
        return agent.ask(q.question)
    except AgentError as exc:
        raise HTTPException(422, str(exc))


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    candidate = (WEB_DIST / path).resolve()
    if path and candidate.is_file() and WEB_DIST.resolve() in candidate.parents:
        return FileResponse(candidate)
    index = WEB_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Dashboard not built. Run: cd web && npm install && npm run build"}, 404)
