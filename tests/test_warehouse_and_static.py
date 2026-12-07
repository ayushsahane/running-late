import io
import zipfile
from datetime import datetime, timezone

import pytest

from conftest import NOW
from runninglate import static_gtfs
from runninglate.config import Feed, feeds
from runninglate.realtime import FetchResult, extract_rows, parse_feed
from runninglate.warehouse import already_ingested, connect, insert_observations, record_run

FEED = Feed(id="adelaide_all", city="adelaide", mode="mixed", url="https://example.invalid")


@pytest.fixture
def con(tmp_path):
    c = connect(str(tmp_path / "test.duckdb"))
    yield c
    c.close()


def test_insert_and_dedupe(con, feed_bytes):
    fetched = datetime.fromtimestamp(NOW + 5, tz=timezone.utc)
    rows, n = extract_rows(parse_feed(feed_bytes), FEED, fetched)
    res = FetchResult(feed=FEED, fetched_at=fetched, http_status=200, feed_ts=datetime.fromtimestamp(NOW, tz=timezone.utc),
                      entities=4, trip_updates=n, rows=rows)
    assert not already_ingested(con, FEED.id, res.feed_ts)
    written = insert_observations(con, rows)
    record_run(con, "run1", res, written, False)
    assert already_ingested(con, FEED.id, res.feed_ts)
    assert con.execute("SELECT count(*) FROM raw.trip_observations").fetchone()[0] == 3
    delay = con.execute("SELECT delay_s FROM raw.trip_observations WHERE trip_id = 'T1'").fetchone()[0]
    assert delay == 180


def test_config_has_all_three_cities():
    cities = {f.city for f in feeds()}
    assert cities == {"adelaide", "sydney", "melbourne"}


def _gtfs_zip(route_cols="route_id,route_short_name,route_type", with_stop_times=True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("routes.txt", f"﻿{route_cols}\nR1,99C,3\n")
        z.writestr("trips.txt", "route_id,service_id,trip_id,trip_headsign\nR1,WK,T1,City\n")
        z.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\nA,Stop A,-34.9,138.6\n")
        if with_stop_times:
            z.writestr("stop_times.txt", "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                                         "T1,08:00:00,08:00:00,A,1\n")
    return buf.getvalue()


def test_load_folder_fills_missing_columns_and_strips_bom(con, tmp_path):
    zpath = tmp_path / "g.zip"
    zpath.write_bytes(_gtfs_zip())
    static_gtfs.ensure_tables(con)
    folder = static_gtfs.extract_gtfs(zpath, None, tmp_path / "x")[0]
    loaded = static_gtfs.load_folder(con, "adelaide", "test", folder, load_stop_times=True)
    assert set(loaded) == {"routes", "trips", "stops", "stop_times"}
    row = con.execute("SELECT route_id, route_short_name, route_long_name FROM raw.gtfs_routes").fetchone()
    assert row == ("R1", "99C", None)


def test_nested_inner_zips(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("2/google_transit.zip", _gtfs_zip())
        z.writestr("3/google_transit.zip", _gtfs_zip())
    folders = static_gtfs.extract_gtfs(outer, ["2/google_transit.zip", "3/google_transit.zip"], tmp_path / "x")
    assert len(folders) == 2 and all((f / "routes.txt").exists() for f in folders)


def test_load_city_skips_unchanged_version(con, monkeypatch, tmp_path):
    monkeypatch.setattr(static_gtfs, "remote_version", lambda cfg, headers, files=None: "v1")

    def fake_download(url, headers, dest):
        dest.write_bytes(_gtfs_zip())
        return dest

    monkeypatch.setattr(static_gtfs, "download", fake_download)
    msg = static_gtfs.load_city(con, "adelaide", log=lambda *_: None)
    assert "loaded timetable v1" in msg and "stop_times=1" in msg
    assert "already loaded" in static_gtfs.load_city(con, "adelaide", log=lambda *_: None)
