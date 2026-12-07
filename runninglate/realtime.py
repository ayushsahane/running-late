"""
Fetch GTFS-Realtime Trip Updates and turn them into compact "observation" rows.

Why one row per trip per snapshot (not every predicted stop)?
A trip update lists predictions for ALL remaining stops; predictions far ahead are
guesses, while the NEXT stop's prediction is close to what actually happens. Keeping
only the next stop gives accurate delays at ~1/30th of the storage. Over many
snapshots each trip is observed at several points along its route, and dbt later
keeps the best observation per (trip, stop).

Trips that haven't started moving yet (next stop more than 15 minutes away) are
skipped: their "delay" is just the timetable (always 0) and would hide real lateness.
"""
from __future__ import annotations

import base64
import binascii
import gzip
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests
from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2 as rt

from .config import Feed

USER_AGENT = "RunningLate/0.1 (portfolio project; github.com/ayushsahane/running-late)"
NEXT_STOP_GRACE_S = 60          # a stop counts as "upcoming" until 60 s after its predicted time
_B64_CHARS = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=\r\n"
HORIZON_S = 15 * 60            # skip trips whose next stop is more than 15 min away (not running yet)
TRIP_STATUS = {v.number: v.name for v in rt.TripDescriptor.ScheduleRelationship.DESCRIPTOR.values}
STOP_STATUS = {v.number: v.name for v in rt.TripUpdate.StopTimeUpdate.ScheduleRelationship.DESCRIPTOR.values}


class FeedError(Exception):
    pass


@dataclass
class FetchResult:
    feed: Feed
    fetched_at: datetime
    http_status: int | None = None
    n_bytes: int = 0
    latency_ms: float = 0.0
    feed_ts: datetime | None = None
    entities: int = 0
    trip_updates: int = 0
    rows: list[dict] = field(default_factory=list)
    error: str | None = None


# ---- HTTP -------------------------------------------------------------------------
def fetch_bytes(feed: Feed, session: requests.Session, tries: int = 3, timeout: int = 30) -> tuple[int, bytes]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/x-protobuf, */*", **feed.headers}
    last_exc: Exception | None = None
    for attempt in range(tries):
        try:
            r = session.get(feed.url, headers=headers, timeout=timeout)
            if r.status_code >= 500 or r.status_code == 429:
                raise FeedError(f"HTTP {r.status_code}")
            return r.status_code, r.content
        except (requests.RequestException, FeedError) as exc:
            last_exc = exc
            time.sleep(2 * (attempt + 1))
    raise FeedError(f"failed after {tries} tries: {last_exc}")


def parse_feed(data: bytes) -> rt.FeedMessage:
    """
    Parse protobuf bytes. Also accepts two non-standard encodings seen in the wild:
    an unlabelled gzip body, and base64 text (Adelaide Metro's beta feed serves the
    protobuf base64-encoded, which is why some tools report it as "invalid").
    """
    msg = rt.FeedMessage()
    body = data.strip()
    if body and not body.translate(None, _B64_CHARS):   # only base64 characters: decode first
        try:
            msg.ParseFromString(base64.b64decode(body, validate=True))
            return msg
        except (binascii.Error, ValueError, DecodeError):
            msg.Clear()
    try:
        msg.ParseFromString(data)
        return msg
    except DecodeError:
        pass
    if data[:2] == b"\x1f\x8b":
        msg.ParseFromString(gzip.decompress(data))
        return msg
    snippet = data[:80].decode("utf-8", "replace").replace("\n", " ")
    raise FeedError(f"not a GTFS-Realtime protobuf (starts with: {snippet!r})")


# ---- extraction ---------------------------------------------------------------------
def _ts(seconds: int | None) -> datetime | None:
    return datetime.fromtimestamp(seconds, tz=timezone.utc) if seconds else None


def _event(stu) -> tuple[int | None, int | None, str]:
    """(predicted unix time, delay seconds, which field the delay came from) for one stop update."""
    for name in ("arrival", "departure"):
        if stu.HasField(name):
            ev = getattr(stu, name)
            t = ev.time if ev.HasField("time") and ev.time > 0 else None
            d = ev.delay if ev.HasField("delay") else None
            if t is not None or d is not None:
                return t, d, name
    return None, None, "none"


def pick_next_stop(stus, now_s: int):
    """First stop whose predicted time hasn't passed (with grace). Falls back to the first update."""
    for stu in stus:
        t, _, _ = _event(stu)
        if t is not None and t >= now_s - NEXT_STOP_GRACE_S:
            return stu
    return stus[0] if stus else None


def extract_rows(msg: rt.FeedMessage, feed: Feed, fetched_at: datetime) -> tuple[list[dict], int]:
    snapshot = _ts(msg.header.timestamp) if msg.header.HasField("timestamp") else None
    snapshot = snapshot or fetched_at
    now_s = int(snapshot.timestamp())
    rows, n_tu = [], 0
    for ent in msg.entity:
        if not ent.HasField("trip_update"):
            continue
        n_tu += 1
        tu = ent.trip_update
        trip = tu.trip
        status = TRIP_STATUS.get(trip.schedule_relationship, str(trip.schedule_relationship))
        stu = pick_next_stop(tu.stop_time_update, now_s) if status != "CANCELED" else None
        t, delay, source = _event(stu) if stu is not None else (None, None, "none")
        if t is not None and t > now_s + HORIZON_S:
            continue                                   # not running yet: delay would just be the timetable
        if delay is None and tu.HasField("delay"):
            delay, source = tu.delay, "trip"
        rows.append({
            "snapshot_ts": snapshot,
            "fetched_at": fetched_at,
            "city": feed.city,
            "feed_id": feed.id,
            "mode": feed.mode,
            "trip_id": trip.trip_id or None,
            "route_id": trip.route_id or None,
            "direction_id": trip.direction_id if trip.HasField("direction_id") else None,
            "start_date": trip.start_date or None,
            "start_time": trip.start_time or None,
            "trip_status": status,
            "vehicle_id": (tu.vehicle.id or tu.vehicle.label or None) if tu.HasField("vehicle") else None,
            "stop_id": (stu.stop_id or None) if stu is not None else None,
            "stop_sequence": stu.stop_sequence if stu is not None and stu.HasField("stop_sequence") else None,
            "stop_status": STOP_STATUS.get(stu.schedule_relationship) if stu is not None else None,
            "predicted_ts": _ts(t),
            "delay_s": delay,
            "delay_source": source,
            "n_stop_updates": len(tu.stop_time_update),
        })
    return rows, n_tu


def collect_feed(feed: Feed, session: requests.Session) -> FetchResult:
    res = FetchResult(feed=feed, fetched_at=datetime.now(timezone.utc))
    if feed.missing_key:
        res.error = f"missing API key: set {feed.missing_key}"
        return res
    start = time.perf_counter()
    try:
        res.http_status, data = fetch_bytes(feed, session)
        res.latency_ms = round((time.perf_counter() - start) * 1000, 1)
        res.n_bytes = len(data)
        if res.http_status != 200:
            raise FeedError(f"HTTP {res.http_status}: {data[:120].decode('utf-8', 'replace')}")
        msg = parse_feed(data)
        res.entities = len(msg.entity)
        res.feed_ts = _ts(msg.header.timestamp) if msg.header.HasField("timestamp") else None
        res.rows, res.trip_updates = extract_rows(msg, feed, res.fetched_at)
    except Exception as exc:                                   # one bad feed never stops the run
        res.latency_ms = res.latency_ms or round((time.perf_counter() - start) * 1000, 1)
        res.error = f"{type(exc).__name__}: {exc}"[:500]
    return res
