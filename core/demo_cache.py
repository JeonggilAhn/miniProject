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


_SEOUL_PREFIXES = ("서울특별시", "서울시", "서울")


def _squash(address: str) -> str:
    return _WS.sub(" ", (address or "").replace("　", " ")).strip()


def normalize_address(address: str) -> str:
    """Cache key form: whitespace collapsed (full-width too), leading 서울특별시/서울시/서울 dropped."""
    text = _squash(address)
    for prefix in _SEOUL_PREFIXES:
        if text.startswith(prefix + " "):
            return text[len(prefix):].strip()
    return text


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def cache_dir() -> Path:
    return data_dir() / "demo_cache"


def cache_path(address: str) -> Path:
    return cache_dir() / f"{_digest(normalize_address(address))}.json"


def _candidate_paths(address: str) -> list[Path]:
    """New key first, then keys of files built before prefix stripping (whitespace-only key, with prefixes)."""
    core = normalize_address(address)
    keys = [core, _squash(address)] + [f"{p} {core}" for p in _SEOUL_PREFIXES]
    seen: list[Path] = []
    for k in keys:
        path = cache_dir() / f"{_digest(k)}.json"
        if path not in seen:
            seen.append(path)
    return seen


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
        path = next((p for p in _candidate_paths(address) if p.is_file()), None)
        if path is None:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not _valid(data):
            return None
        return Location(**{k: data.get(k) for k in _FIELDS})
    except Exception:
        return None
