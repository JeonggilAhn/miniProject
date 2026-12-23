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


def load(address: str) -> Location | None:
    try:
        path = cache_path(address)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("gu"):
            return None
        return Location(**{k: data.get(k) for k in _FIELDS})
    except Exception:
        return None
