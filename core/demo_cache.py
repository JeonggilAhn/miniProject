"""Demo address cache (docs 5.1): Location-derived values only, file name = sha256(normalized address)[:16].

Never stores the address text or Kakao raw responses.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .artifacts import data_dir
from .types import Location

_WS = re.compile(r"\s+")
_FIELDS = ("road_key", "jibun_key", "gu", "dong_code", "dong_name", "lat", "lng")


def normalize_address(address: str) -> str:
    """Same whitespace cleanup geocode() uses for its query."""
    return _WS.sub(" ", address or "").strip()


def cache_dir() -> Path:
    return data_dir() / "demo_cache"


def cache_path(address: str) -> Path:
    digest = hashlib.sha256(normalize_address(address).encode("utf-8")).hexdigest()[:16]
    return cache_dir() / f"{digest}.json"


def save(address: str, loc: Location) -> Path:
    path = cache_path(address)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {k: getattr(loc, k) for k in _FIELDS}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _valid(data) -> bool:
    """Shape check: str keys, gu ends with '구', coordinates inside Seoul (or absent)."""
    if not isinstance(data, dict):
        return False
    gu = data.get("gu")
    if not isinstance(gu, str) or not gu.endswith("구"):
        return False
    for k in ("road_key", "jibun_key", "dong_code", "dong_name"):
        if data.get(k) is not None and not isinstance(data.get(k), str):
            return False
    lat, lng = data.get("lat"), data.get("lng")
    if lat is None and lng is None:
        return True
    try:
        return 37.41 <= float(lat) <= 37.72 and 126.76 <= float(lng) <= 127.19
    except (TypeError, ValueError):
        return False


def load(address: str) -> Location | None:
    try:
        path = cache_path(address)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not _valid(data):
            return None
        return Location(**{k: data.get(k) for k in _FIELDS})
    except Exception:
        return None
