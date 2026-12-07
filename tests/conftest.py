import sys
from pathlib import Path

import pytest
from google.transit import gtfs_realtime_pb2 as rt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NOW = 1_765_000_000  # fixed "feed time" for tests


def make_feed(trips: list[dict], ts: int | None = NOW) -> bytes:
    """Build a GTFS-Realtime FeedMessage. Each trip: id, route, status, stops=[(stop, seq, time, delay)], trip_delay."""
    msg = rt.FeedMessage()
    msg.header.gtfs_realtime_version = "2.0"
    if ts is not None:
        msg.header.timestamp = ts
    for i, t in enumerate(trips):
        ent = msg.entity.add()
        ent.id = str(i)
        tu = ent.trip_update
        tu.trip.trip_id = t["id"]
        tu.trip.route_id = t.get("route", "R1")
        if t.get("status") == "CANCELED":
            tu.trip.schedule_relationship = rt.TripDescriptor.CANCELED
        if "trip_delay" in t:
            tu.delay = t["trip_delay"]
        if "vehicle" in t:
            tu.vehicle.id = t["vehicle"]
        for stop, seq, when, delay in t.get("stops", []):
            stu = tu.stop_time_update.add()
            stu.stop_id = stop
            stu.stop_sequence = seq
            if when is not None:
                stu.arrival.time = when
            if delay is not None:
                stu.arrival.delay = delay
    # an entity without a trip update (e.g. an alert) must be ignored
    msg.entity.add().id = "alert-only"
    return msg.SerializeToString()


@pytest.fixture
def feed_bytes():
    return make_feed([
        {"id": "T1", "vehicle": "bus-7", "stops": [("A", 1, NOW - 300, 120), ("B", 2, NOW + 60, 180), ("C", 3, NOW + 600, 200)]},
        {"id": "T2", "status": "CANCELED"},
        {"id": "T3", "trip_delay": -45, "stops": [("X", 5, None, None)]},
    ])
