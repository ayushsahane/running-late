"""
Load static GTFS timetables (routes, trips, stops, calendars, optionally stop_times).

Static data turns ids into names ("route 2436_390X" -> "390X City - Bondi Junction"),
says what mode a route is (Adelaide mixes buses, trains and trams in one feed), and
for Adelaide provides the timetable used by the trip reliability feature.

Every table keeps a fixed set of text columns (missing ones become NULL) so the three
cities' slightly different files land in the same tables. dbt casts types later.
"""
from __future__ import annotations

import hashlib
import io
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import auth_headers, cities
from .realtime import USER_AGENT

COLUMNS = {
    "routes": ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type", "route_color"],
    "trips": ["route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "shape_id"],
    "stops": ["stop_id", "stop_code", "stop_name", "stop_lat", "stop_lon", "location_type", "parent_station"],
    "calendar": ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
                 "sunday", "start_date", "end_date"],
    "calendar_dates": ["service_id", "date", "exception_type"],
    "stop_times": ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"],
}


def ensure_tables(con) -> None:
    for table, cols in COLUMNS.items():
        col_sql = ", ".join(f"{c} VARCHAR" for c in cols)
        con.execute(f"CREATE TABLE IF NOT EXISTS raw.gtfs_{table} (city VARCHAR, source VARCHAR, {col_sql})")


def download(url: str, headers: dict, dest: Path) -> Path:
    with requests.get(url, headers={"User-Agent": USER_AGENT, **headers}, stream=True, timeout=300) as r:
        r.raise_for_status()
        r.raw.decode_content = True          # undo HTTP gzip compression (Transport for NSW uses it)
        with open(dest, "wb") as f:
            shutil.copyfileobj(r.raw, f, length=1 << 20)
    return dest


def extract_gtfs(zip_path: Path, inner: list[str] | None, out_dir: Path) -> list[Path]:
    """Unzip a GTFS bundle (or the listed inner bundles). Returns one folder per bundle."""
    folders = []
    with zipfile.ZipFile(zip_path) as outer:
        if not inner:
            target = out_dir / zip_path.stem
            outer.extractall(target)
            folders.append(_gtfs_root(target))
        else:
            for name in inner:
                target = out_dir / name.replace("/", "_").replace(".zip", "")
                with zipfile.ZipFile(io.BytesIO(outer.read(name))) as z:
                    z.extractall(target)
                folders.append(_gtfs_root(target))
    return folders


def _gtfs_root(folder: Path) -> Path:
    """Some zips put the .txt files in a sub-folder; find the folder holding routes.txt."""
    hits = sorted(folder.rglob("routes.txt"))
    return hits[0].parent if hits else folder


def _select_list(con, csv_path: Path, wanted: list[str]) -> str:
    present = {row[0].strip().lstrip("﻿") for row in con.execute(
        f"DESCRIBE SELECT * FROM read_csv('{csv_path}', all_varchar=true, header=true)").fetchall()}
    return ", ".join(f'"{c}"' if c in present else f"NULL AS {c}" for c in wanted)


def load_folder(con, city: str, source: str, folder: Path, load_stop_times: bool) -> list[str]:
    loaded = []
    for table, cols in COLUMNS.items():
        if table == "stop_times" and not load_stop_times:
            continue
        csv_path = folder / f"{table}.txt"
        if not csv_path.exists():
            continue
        select = _select_list(con, csv_path, cols)
        con.execute(f"INSERT INTO raw.gtfs_{table} SELECT ?, ?, {select} "
                    f"FROM read_csv('{csv_path}', all_varchar=true, header=true)", [city, source])
        loaded.append(table)
    return loaded


def current_version(con, city: str) -> str | None:
    row = con.execute("SELECT version FROM raw.static_versions WHERE city = ? "
                      "ORDER BY loaded_at DESC LIMIT 1", [city]).fetchone()
    return row[0] if row else None


def remote_version(city_cfg: dict, headers: dict, files: list[Path] | None = None) -> str | None:
    url = city_cfg["static"].get("version_url")
    if url:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        return r.text.strip()[:100]
    if files:                                   # no version endpoint: fingerprint the downloads
        h = hashlib.sha256()
        for p in files:
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        return "sha256:" + h.hexdigest()[:16]
    return None


def load_city(con, city: str, force: bool = False, log=print) -> str:
    cfg = cities()[city]
    headers, missing = auth_headers(cfg.get("auth"))
    ensure_tables(con)
    version = None
    if cfg["static"].get("version_url"):
        version = remote_version(cfg, headers)
        if not force and version and version == current_version(con, city):
            return f"{city}: timetable {version} already loaded, nothing to do"

    tmp = Path(tempfile.mkdtemp(prefix=f"gtfs_{city}_"))
    try:
        downloads, skipped = [], []
        for i, src in enumerate(cfg["static"]["sources"]):
            src_headers = {} if src.get("no_auth") else headers
            if missing and not src.get("no_auth"):
                return f"{city}: skipped, missing API key {missing}"
            log(f"  downloading {src['url']}")
            path = download(src["url"], src_headers, tmp / f"src{i}.zip")
            if not zipfile.is_zipfile(path):            # e.g. an error page instead of a timetable
                head = path.read_bytes()[:120].decode("utf-8", "replace").replace("\n", " ")
                log(f"  SKIPPED (not a zip file): {src['url']}\n    starts with: {head!r}")
                skipped.append(src["url"])
                continue
            downloads.append((src, path))
        if not downloads:
            raise ValueError(f"no valid timetable downloads for {city}")
        if version is None:
            version = remote_version(cfg, headers, [p for _, p in downloads])
            if not force and version == current_version(con, city):
                return f"{city}: timetable unchanged ({version}), nothing to do"

        for table in COLUMNS:                    # replace this city's rows
            con.execute(f"DELETE FROM raw.gtfs_{table} WHERE city = ?", [city])
        loaded: set[str] = set()
        for src, path in downloads:
            for folder in extract_gtfs(path, src.get("inner"), tmp / "x"):
                source = f"{src['url'].rsplit('/', 1)[-1]}:{folder.name}"
                loaded.update(load_folder(con, city, source, folder, cfg["static"].get("load_stop_times", False)))
        con.execute("INSERT INTO raw.static_versions VALUES (?, ?, ?, ?)",
                    [city, version, datetime.now(timezone.utc), ",".join(sorted(loaded))])
        counts = {t: con.execute(f"SELECT count(*) FROM raw.gtfs_{t} WHERE city = ?", [city]).fetchone()[0]
                  for t in sorted(loaded)}
        note = f" (skipped {len(skipped)} bad download(s))" if skipped else ""
        return f"{city}: loaded timetable {version}{note}: " + ", ".join(f"{t}={n:,}" for t, n in counts.items())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
