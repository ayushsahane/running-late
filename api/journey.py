"""
Journey: how reliable is a direct trip between two Adelaide stops?

The timetable says when a bus *should* reach your stop. The last 28 days of live data say
how late it usually is at that stop at that hour. Together they answer the real question:
"to arrive by 9:00, which bus do I actually need to catch?"

How it works
  1. Stops within WALK_M of each chosen stop count (both sides of the road, nearby stops).
  2. Direct options = stopping patterns that call near the start and later near the end.
  3. Lateness at the end stop comes from mart_stop_patterns, pooled over the end stop and
     its neighbours on the same route (delays build up gradually along a route, and each
     single stop only has a handful of observations), at that hour +/- 1.
     Too little data there -> the route's average at that hour -> the route's overall average.
  4. "Reliable" bus = the latest one whose scheduled arrival plus its bad-day delay
     (90th percentile) is still before your arrive-by time.
"""
from __future__ import annotations

import re
from collections import defaultdict

WALK_M = 300            # stops within this distance of the chosen stop count as the same stop
NEIGHBOUR_STOPS = 3     # pool delays over this many stops either side of the end stop
MIN_EVENTS = 15         # fewer observations than this -> fall back to route-level patterns
DAY_TYPES = ("weekday", "saturday", "sunday")

JOURNEY_TABLES = ("mart_journey_stops", "mart_journey_patterns", "mart_journey_pattern_stops",
                  "mart_journey_departures", "mart_stop_patterns", "mart_route_patterns",
                  "mart_route_league")

# metres between two points (fine at city scale)
_DIST = ("111320 * sqrt(power({a}.lat - {b}.lat, 2) + "
         "power(({a}.lon - {b}.lon) * cos(radians({a}.lat)), 2))")


def hhmm(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    s = int(round(seconds)) % (24 * 3600)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}"


def parse_hhmm(text: str) -> int:
    h, m = text.strip().split(":")
    h, m = int(h), int(m)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError
    return h * 3600 + m * 60


# Adelaide Metro abbreviates road types in stop names ("North Tce", "Anzac Hwy")
_ROAD_WORDS = {"street": "st", "road": "rd", "terrace": "tce", "avenue": "ave", "highway": "hwy",
               "parade": "pde", "drive": "dr", "place": "pl", "court": "ct", "crescent": "cres",
               "boulevard": "blvd", "square": "sq", "lane": "la", "grove": "gr", "mount": "mt"}


def search_stops(store, q: str, limit: int = 12) -> list[dict]:
    """Stops whose name contains every word typed (any order), or a stop code / route name."""
    q = q.strip()
    if len(q) < 2:
        return []
    words = re.findall(r"[a-z]+|[0-9]+", q.lower())[:6]          # "stop4" -> stop, 4
    if not words:
        return []
    conds, params = [], []
    for w in words:
        alt = _ROAD_WORDS.get(w)
        if alt:
            conds.append("(stop_name ilike ? or stop_name ilike ?)")
            params += [f"%{w}%", f"%{alt}%"]
        else:
            conds.append("stop_name ilike ?")
            params.append(f"%{w}%")
    return store.query(f"""
        select stop_id, stop_code, stop_name, routes, n_routes, lat, lon
        from mart_journey_stops
        where ({' and '.join(conds)})
           or coalesce(stop_code, '') = ?
           or list_contains(string_split(upper(routes), ', '), upper(?))
        order by (stop_name ilike ?) desc, n_routes desc, stop_name
        limit ?""", [*params, q, q, f"%{q}%", limit])


def _options(store, from_id: str, to_id: str) -> list[dict]:
    """Best boarding/alighting stop pair for every pattern that goes from near A to near B."""
    return store.query(f"""
        with a as (select * from mart_journey_stops where stop_id = ?),
             b as (select * from mart_journey_stops where stop_id = ?),
             near_a as (select s.stop_id, s.stop_name, {_DIST.format(a='s', b='a')} as walk_m
                        from mart_journey_stops s, a where abs(s.lat - a.lat) < 0.005
                          and {_DIST.format(a='s', b='a')} <= {WALK_M}),
             near_b as (select s.stop_id, s.stop_name, {_DIST.format(a='s', b='b')} as walk_m
                        from mart_journey_stops s, b where abs(s.lat - b.lat) < 0.005
                          and {_DIST.format(a='s', b='b')} <= {WALK_M}),
             board as (select ps.*, na.stop_name, na.walk_m from mart_journey_pattern_stops ps
                       join near_a na using (stop_id)),
             alight as (select ps.*, nb.stop_name, nb.walk_m from mart_journey_pattern_stops ps
                        join near_b nb using (stop_id)),
             pairs as (
                select bo.pattern_id,
                       bo.pos as board_pos, bo.stop_id as board_stop_id, bo.stop_name as board_stop,
                       round(bo.walk_m) as board_walk_m, bo.dep_offset_s,
                       al.pos as alight_pos, al.stop_id as alight_stop_id, al.stop_name as alight_stop,
                       round(al.walk_m) as alight_walk_m, al.arr_offset_s
                from board bo join alight al on al.pattern_id = bo.pattern_id and al.pos > bo.pos
                qualify row_number() over (partition by bo.pattern_id
                                           order by bo.walk_m + al.walk_m, al.pos - bo.pos) = 1)
        select p.route_id, p.route_name, p.route_long_name, p.mode, p.route_color, p.headsign,
               pairs.*, (pairs.arr_offset_s - pairs.dep_offset_s) as ride_s
        from pairs join mart_journey_patterns p using (pattern_id)
        where pairs.arr_offset_s >= pairs.dep_offset_s""", [from_id, to_id])


def _neighbour_stops(store, options: list[dict]) -> dict[str, set[str]]:
    """pattern_id -> stops within NEIGHBOUR_STOPS positions of its alighting stop."""
    if not options:
        return {}
    values = ", ".join("(?, ?)" for _ in options)
    params = [x for o in options for x in (o["pattern_id"], o["alight_pos"])]
    rows = store.query(f"""
        with wanted(pattern_id, alight_pos) as (values {values})
        select ps.pattern_id, ps.stop_id
        from mart_journey_pattern_stops ps join wanted w using (pattern_id)
        where abs(ps.pos - w.alight_pos) <= {NEIGHBOUR_STOPS}""", params)
    out: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        out[r["pattern_id"]].add(r["stop_id"])
    return out


class Reliability:
    """Looks up how late a route usually is near a stop at a given hour."""

    def __init__(self, store, options: list[dict], day_type: str):
        self.day_type = day_type
        self.near = _neighbour_stops(store, options)
        routes = sorted({o["route_id"] for o in options})
        self.stop_rows: dict[str, list[dict]] = defaultdict(list)
        self.route_rows: dict[str, list[dict]] = defaultdict(list)
        self.route_overall: dict[str, dict] = {}
        if not routes:
            return
        marks = ", ".join("?" for _ in routes)
        for r in store.query(f"""
                select route_id, stop_id, local_hour, events, on_time_pct, early_pct,
                       median_delay_min, p90_delay_min
                from mart_stop_patterns where city = 'adelaide' and day_type = ? and route_id in ({marks})""",
                             [day_type, *routes]):
            self.stop_rows[r["route_id"]].append(r)
        for r in store.query(f"""
                select route_id, local_hour, events, on_time_pct, early_pct, median_delay_min, p90_delay_min
                from mart_route_patterns where city = 'adelaide' and day_type = ? and route_id in ({marks})""",
                             [day_type, *routes]):
            self.route_rows[r["route_id"]].append(r)
        for r in store.query(f"""
                select route_id, events, on_time_pct, early_pct, median_delay_min, p90_delay_min
                from mart_route_league where city = 'adelaide' and route_id in ({marks})""", routes):
            self.route_overall[r["route_id"]] = r

    @staticmethod
    def _pool(rows: list[dict]) -> dict | None:
        n = sum(r["events"] for r in rows)
        if n == 0:
            return None

        def w(key):  # events-weighted average (an approximation for the percentiles)
            return round(sum((r[key] or 0) * r["events"] for r in rows) / n, 1)
        return {"events": n, "on_time_pct": w("on_time_pct"), "early_pct": w("early_pct"),
                "median_delay_min": w("median_delay_min"), "p90_delay_min": w("p90_delay_min")}

    def at(self, route_id: str, pattern_id: str, hour: int) -> dict | None:
        hours = {(hour - 1) % 24, hour, (hour + 1) % 24}
        stops = self.near.get(pattern_id, set())
        pooled = self._pool([r for r in self.stop_rows.get(route_id, [])
                             if r["stop_id"] in stops and r["local_hour"] in hours])
        if pooled and pooled["events"] >= MIN_EVENTS:
            return {**pooled, "basis": "stop"}
        pooled = self._pool([r for r in self.route_rows.get(route_id, []) if r["local_hour"] in hours])
        if pooled and pooled["events"] >= MIN_EVENTS:
            return {**pooled, "basis": "route_hour"}
        overall = self.route_overall.get(route_id)
        if overall and overall["events"]:
            return {k: overall[k] for k in ("events", "on_time_pct", "early_pct",
                                            "median_delay_min", "p90_delay_min")} | {"basis": "route"}
        return None


def plan(store, from_id: str, to_id: str, day_type: str, arrive_by_s: int | None) -> dict:
    stops = {r["stop_id"]: r for r in store.query(
        "select stop_id, stop_code, stop_name, lat, lon, routes from mart_journey_stops "
        "where stop_id in (?, ?)", [from_id, to_id])}
    if from_id not in stops or to_id not in stops:
        raise LookupError("Unknown stop. Pick both stops from the search list.")
    options = _options(store, from_id, to_id)
    result: dict = {"from": stops[from_id], "to": stops[to_id], "day_type": day_type,
                    "walk_m": WALK_M, "options": [], "departures": [], "hourly": [], "plan": None}
    if not options:
        return result

    rel = Reliability(store, options, day_type)
    by_pattern = {o["pattern_id"]: o for o in options}
    marks = ", ".join("?" for _ in by_pattern)
    starts = store.query(f"""
        select pattern_id, start_s from mart_journey_departures
        where day_type = ? and pattern_id in ({marks}) order by start_s""", [day_type, *by_pattern])

    deps = []
    for s in starts:
        o = by_pattern[s["pattern_id"]]
        board_s = s["start_s"] + o["dep_offset_s"]
        arrive_s = s["start_s"] + o["arr_offset_s"]
        r = rel.at(o["route_id"], o["pattern_id"], (arrive_s // 3600) % 24)
        late_typ = r["median_delay_min"] * 60 if r else None
        late_bad = max(r["p90_delay_min"], 0) * 60 if r else None
        deps.append({
            "route_id": o["route_id"], "route_name": o["route_name"], "route_color": o["route_color"],
            "mode": o["mode"], "headsign": o["headsign"], "pattern_id": o["pattern_id"],
            "board_s": board_s, "arrive_s": arrive_s,
            "board": hhmm(board_s), "arrive": hhmm(arrive_s),
            "usually": hhmm(arrive_s + late_typ) if r else None,
            "bad_day": hhmm(arrive_s + late_bad) if r else None,
            "bad_day_s": arrive_s + late_bad if r else None,
            "typical_late_min": round(late_typ / 60, 1) if r else None,
            "bad_day_late_min": round(late_bad / 60, 1) if r else None,
            "on_time_pct": r["on_time_pct"] if r else None,
            "early_pct": r["early_pct"] if r else None,
            "basis": r["basis"] if r else None, "events": r["events"] if r else 0,
        })
    deps.sort(key=lambda d: (d["board_s"], d["route_name"]))

    # one row per route/direction for the "how you can get there" list
    grouped: dict[tuple, dict] = {}
    for o in options:
        key = (o["route_id"], o["board_stop_id"], o["alight_stop_id"])
        trips = sum(1 for d in deps if d["pattern_id"] == o["pattern_id"])
        g = grouped.setdefault(key, {k: o[k] for k in (
            "route_id", "route_name", "route_long_name", "mode", "route_color", "headsign",
            "board_stop", "board_stop_id", "board_walk_m", "alight_stop", "alight_stop_id", "alight_walk_m")}
                               | {"ride_min": round(o["ride_s"] / 60), "trips": 0})
        g["trips"] += trips
    result["options"] = sorted(grouped.values(), key=lambda g: (-g["trips"], g["ride_min"]))

    # hour-by-hour reliability (by scheduled arrival hour), weighted by departures
    hours: dict[int, list[dict]] = defaultdict(list)
    for d in deps:
        if d["on_time_pct"] is not None:
            hours[(d["arrive_s"] // 3600) % 24].append(d)
    for h in sorted(hours):
        ds = hours[h]
        n = len(ds)
        result["hourly"].append({
            "hour": h, "departures": n,
            "on_time_pct": round(sum(d["on_time_pct"] for d in ds) / n, 1),
            "typical_late_min": round(sum(d["typical_late_min"] for d in ds) / n, 1),
            "bad_day_late_min": round(sum(d["bad_day_late_min"] for d in ds) / n, 1),
        })

    if arrive_by_s is not None:
        result["plan"] = _arrive_by(deps, arrive_by_s)
        lo, hi = arrive_by_s - 75 * 60, arrive_by_s + 15 * 60
        reliable = result["plan"]["reliable_choice"]
        if reliable:                      # always show the bus we recommend
            lo = min(lo, parse_hhmm(reliable["arrive"]) - 60)
        result["departures"] = [d for d in deps if lo <= d["arrive_s"] <= hi]
    else:
        result["departures"] = deps
    for d in result["departures"]:
        d.pop("bad_day_s", None)
    return result


def _arrive_by(deps: list[dict], target_s: int) -> dict:
    """Timetable answer vs. reliable answer for arriving by target_s."""
    timetable = [d for d in deps if d["arrive_s"] <= target_s]
    reliable = [d for d in timetable if d["bad_day_s"] is not None and d["bad_day_s"] <= target_s]
    tt = max(timetable, key=lambda d: d["board_s"]) if timetable else None
    ok = max(reliable, key=lambda d: d["board_s"]) if reliable else None

    def brief(d):
        return None if d is None else {k: d[k] for k in (
            "route_name", "route_color", "mode", "headsign", "board", "arrive", "usually", "bad_day",
            "on_time_pct", "early_pct", "basis", "events")}
    return {
        "arrive_by": hhmm(target_s),
        "timetable_choice": brief(tt),
        "reliable_choice": brief(ok),
        "extra_min": round((tt["board_s"] - ok["board_s"]) / 60) if tt and ok else None,
        "has_data": any(d["basis"] for d in timetable),
    }
