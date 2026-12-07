import gzip
from datetime import datetime, timezone

import pytest

from conftest import NOW, make_feed
from runninglate.config import Feed
from runninglate.realtime import FeedError, collect_feed, extract_rows, parse_feed

FEED = Feed(id="test_feed", city="adelaide", mode="mixed", url="https://example.invalid/tu")
FETCHED = datetime.fromtimestamp(NOW + 5, tz=timezone.utc)


def rows_for(data: bytes):
    rows, n = extract_rows(parse_feed(data), FEED, FETCHED)
    return {r["trip_id"]: r for r in rows}, n


def test_counts_only_trip_updates(feed_bytes):
    rows, n = rows_for(feed_bytes)
    assert n == 3 and set(rows) == {"T1", "T2", "T3"}


def test_picks_next_upcoming_stop_not_a_passed_one(feed_bytes):
    r = rows_for(feed_bytes)[0]["T1"]
    assert r["stop_id"] == "B" and r["stop_sequence"] == 2
    assert r["delay_s"] == 180 and r["delay_source"] == "arrival"
    assert r["vehicle_id"] == "bus-7" and r["n_stop_updates"] == 3


def test_cancelled_trip_kept_without_stop(feed_bytes):
    r = rows_for(feed_bytes)[0]["T2"]
    assert r["trip_status"] == "CANCELED" and r["stop_id"] is None and r["delay_s"] is None


def test_falls_back_to_trip_level_delay(feed_bytes):
    r = rows_for(feed_bytes)[0]["T3"]
    assert r["delay_s"] == -45 and r["delay_source"] == "trip"


def test_snapshot_uses_feed_timestamp_or_fetch_time(feed_bytes):
    r = rows_for(feed_bytes)[0]["T1"]
    assert r["snapshot_ts"] == datetime.fromtimestamp(NOW, tz=timezone.utc)
    r2 = rows_for(make_feed([{"id": "Z", "stops": [("A", 1, NOW, 0)]}], ts=None))[0]["Z"]
    assert r2["snapshot_ts"] == FETCHED


def test_all_stops_passed_falls_back_to_first_update():
    data = make_feed([{"id": "T", "stops": [("A", 1, NOW - 900, 30), ("B", 2, NOW - 600, 40)]}])
    assert rows_for(data)[0]["T"]["stop_id"] == "A"


def test_parse_accepts_unlabelled_gzip(feed_bytes):
    assert len(parse_feed(gzip.compress(feed_bytes)).entity) == 4


def test_parse_accepts_base64_body(feed_bytes):
    """Adelaide Metro's beta feed serves the protobuf base64-encoded."""
    import base64
    assert len(parse_feed(base64.b64encode(feed_bytes)).entity) == 4


def test_skips_trips_not_running_yet():
    data = make_feed([
        {"id": "SOON", "stops": [("A", 1, NOW + 300, 60)]},
        {"id": "LATER", "stops": [("A", 1, NOW + 3600, 0)]},   # first stop an hour away
    ])
    rows, n = rows_for(data)
    assert n == 2 and set(rows) == {"SOON"}


def test_parse_rejects_html_with_helpful_message():
    with pytest.raises(FeedError, match="not a GTFS-Realtime protobuf"):
        parse_feed(b"<html><body>Service unavailable</body></html>")


class FakeResponse:
    def __init__(self, status, content):
        self.status_code, self.content = status, content


class FakeSession:
    def __init__(self, status=200, content=b""):
        self.status, self.content, self.calls = status, content, 0

    def get(self, url, headers=None, timeout=None):
        self.calls += 1
        return FakeResponse(self.status, self.content)


def test_collect_feed_success(feed_bytes):
    res = collect_feed(FEED, FakeSession(200, feed_bytes))
    assert res.error is None and res.trip_updates == 3 and len(res.rows) == 3 and res.entities == 4


def test_collect_feed_auth_error_is_recorded_not_raised():
    res = collect_feed(FEED, FakeSession(401, b"Unauthorized"))
    assert res.http_status == 401 and "HTTP 401" in res.error and res.rows == []


def test_missing_key_skips_request():
    feed = Feed(id="x", city="sydney", mode="bus", url="https://example.invalid", missing_key="TFNSW_API_KEY")
    session = FakeSession(200, b"")
    res = collect_feed(feed, session)
    assert "TFNSW_API_KEY" in res.error and session.calls == 0


def test_server_errors_are_retried(monkeypatch):
    monkeypatch.setattr("runninglate.realtime.time.sleep", lambda s: None)
    session = FakeSession(503, b"busy")
    res = collect_feed(FEED, session)
    assert session.calls == 3 and "failed after 3 tries" in res.error
