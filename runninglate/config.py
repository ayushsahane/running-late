"""Load config/feeds.yaml and build per-feed request settings."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FEEDS_FILE = ROOT / "config" / "feeds.yaml"

try:                                   # local development: read keys from .env
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:                    # pragma: no cover
    pass


@dataclass(frozen=True)
class Feed:
    id: str
    city: str
    mode: str
    url: str
    headers: dict = field(default_factory=dict)
    missing_key: str | None = None     # env var name if the key isn't set


@lru_cache
def cities() -> dict:
    with open(FEEDS_FILE) as f:
        return yaml.safe_load(f)["cities"]


def auth_headers(auth: dict | None) -> tuple[dict, str | None]:
    """Return (headers, name of missing env var or None)."""
    if not auth:
        return {}, None
    key = os.getenv(auth["env"], "").strip()
    if not key:
        return {}, auth["env"]
    value = auth.get("prefix", "") + key
    headers = {auth["header"]: value}
    for extra in auth.get("extra_headers", []):
        headers[extra] = key
    return headers, None


def feeds(only_city: str | None = None) -> list[Feed]:
    out = []
    for city_id, city in cities().items():
        if only_city and city_id != only_city:
            continue
        headers, missing = auth_headers(city.get("auth"))
        for f in city["feeds"]:
            out.append(Feed(id=f["id"], city=city_id, mode=f["mode"], url=f["url"],
                            headers=headers, missing_key=missing))
    return out


def warehouse_target() -> str:
    """
    Where data goes:
      WAREHOUSE=md:running_late   -> MotherDuck (needs MOTHERDUCK_TOKEN)
      WAREHOUSE=data/dev.duckdb   -> a local DuckDB file (default, for development)
    """
    return os.getenv("WAREHOUSE", str(ROOT / "data" / "dev.duckdb"))
