"""Kakao Local address search -> Location. Memory cache only; raw responses never leave this module."""
from __future__ import annotations

import dataclasses
import logging
import math
import os
import re
import time

import requests

from .types import GeocodeError, InputError, Location

log = logging.getLogger("core.geocode")

_BASE = "https://dapi.kakao.com/v2/local"
CALL_TIMEOUT = 2.0
TOTAL_BUDGET = 3.0
_CACHE_MAX = 256
_cache: dict[str, Location] = {}
_point_cache: dict[str, tuple[Location, str]] = {}
_WS = re.compile(r"\s+")
_SEOUL_LAT = (37.41, 37.72)
_SEOUL_LNG = (126.76, 127.19)


def clear_cache() -> None:
    _cache.clear()
    _point_cache.clear()


def _num(value) -> int:
    s = str(value or "").strip()
    return int(s) if s.isdigit() else 0


def _get(path: str, params: dict, key: str, deadline: float) -> dict:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise GeocodeError("timeout")
    try:
        resp = requests.get(f"{_BASE}/{path}", params=params,
                            headers={"Authorization": f"KakaoAK {key}"},
                            timeout=min(CALL_TIMEOUT, remaining))
    except requests.Timeout:
        raise GeocodeError("timeout") from None
    except Exception:
        raise GeocodeError("error") from None
    if resp.status_code == 429:
        raise GeocodeError("quota")
    if resp.status_code in (401, 403):
        raise GeocodeError("auth")
    if resp.status_code != 200:
        log.warning("kakao http %s", resp.status_code)
        raise GeocodeError("error")
    try:
        data = resp.json()
    except ValueError:
        raise GeocodeError("error") from None
    if not isinstance(data, dict):
        raise GeocodeError("error")
    return data


def normalize_road_name(name: str) -> str:
    """Whitespace-free road name ('상계로 12길' -> '상계로12길')."""
    return _WS.sub("", name or "")


def make_road_key(gu: str, road_name: str, main_no, sub_no) -> str:
    return f"{gu}|{normalize_road_name(road_name)}|{_num(main_no)}-{_num(sub_no)}"


def make_jibun_key(gu: str, dong: str, main_no, sub_no) -> str:
    return f"{gu}|{_WS.sub('', dong or '')}|{_num(main_no)}-{_num(sub_no)}"


def _to_float(value) -> float | None:
    try:
        v = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _latlng(x, y) -> tuple[float | None, float | None]:
    """Kakao x=lng, y=lat. Both must parse and lie in the valid WGS84 range, else (None, None)."""
    lng, lat = _to_float(x), _to_float(y)
    if lat is None or lng is None or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None, None
    return lat, lng


def parse_document(doc: dict) -> tuple[Location, tuple[str, str] | None]:
    """Return Location (dong fields from h_code only) and (x, y) when h_code is empty."""
    addr = doc.get("address") or {}
    road = doc.get("road_address") or {}
    region1 = road.get("region_1depth_name") or addr.get("region_1depth_name") or ""
    if region1 not in ("서울", "서울특별시"):
        raise GeocodeError("outside_seoul")
    gu = road.get("region_2depth_name") or addr.get("region_2depth_name") or ""
    if not gu:
        raise GeocodeError("not_found")
    road_key = ""
    if road.get("road_name"):
        road_key = make_road_key(gu, road["road_name"], road.get("main_building_no"),
                                 road.get("sub_building_no"))
    jibun_key = ""
    if addr.get("region_3depth_name"):
        jibun_key = make_jibun_key(gu, addr["region_3depth_name"], addr.get("main_address_no"),
                                   addr.get("sub_address_no"))
    if not road_key and not jibun_key:
        raise GeocodeError("not_found")
    h_code = str(addr.get("h_code") or "").strip()
    dong_code = h_code[:8] if len(h_code) >= 8 else None
    dong_name = addr.get("region_3depth_h_name") or None
    need_coord = None
    if dong_code is None:
        x, y = doc.get("x"), doc.get("y")
        if x and y:
            need_coord = (str(x), str(y))
    lat, lng = _latlng(doc.get("x"), doc.get("y"))
    return Location(road_key, jibun_key, gu, dong_code, dong_name, lat, lng), need_coord


def _region_h(x: str, y: str, key: str, deadline: float) -> tuple[str | None, str | None]:
    data = _get("geo/coord2regioncode.json", {"x": x, "y": y, "input_coord": "WGS84"}, key, deadline)
    for doc in data.get("documents") or []:
        if doc.get("region_type") == "H":
            code = str(doc.get("code") or "")
            return (code[:8] if len(code) >= 8 else None), (doc.get("region_3depth_name") or None)
    return None, None


def _coord(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError("invalid_coord", field)
    v = float(value)
    if not math.isfinite(v):
        raise InputError("invalid_coord", field)
    return v


def geocode_point(lat: float, lng: float) -> tuple[Location, str]:
    """Map click (WGS84) -> (Location, display address). Road address preferred, else jibun."""
    lat_f, lng_f = _coord(lat, "lat"), _coord(lng, "lng")
    if not (_SEOUL_LAT[0] <= lat_f <= _SEOUL_LAT[1] and _SEOUL_LNG[0] <= lng_f <= _SEOUL_LNG[1]):
        raise GeocodeError("outside_seoul")
    key = os.environ.get("KAKAO_REST_KEY")
    if not key:
        raise GeocodeError("no_key")
    ckey = f"{lat_f:.5f},{lng_f:.5f}"
    hit = _point_cache.get(ckey)
    if hit is not None:
        return hit

    deadline = time.monotonic() + TOTAL_BUDGET
    x, y = f"{lng_f:.6f}", f"{lat_f:.6f}"
    data = _get("geo/coord2address.json", {"x": x, "y": y, "input_coord": "WGS84"}, key, deadline)
    docs = data.get("documents") or []
    if not docs or not isinstance(docs[0], dict):
        raise GeocodeError("not_found")
    doc = docs[0]
    loc, _ = parse_document(doc)
    loc = dataclasses.replace(loc, lat=lat_f, lng=lng_f)
    try:
        code, name = _region_h(x, y, key, deadline)
        loc = dataclasses.replace(loc, dong_code=code, dong_name=loc.dong_name or name)
    except GeocodeError:
        pass  # sales panel falls back to "unmapped"
    road = doc.get("road_address") or {}
    addr = doc.get("address") or {}
    display = str(road.get("address_name") or addr.get("address_name") or "").strip()
    if not display:
        raise GeocodeError("not_found")
    if len(_point_cache) >= _CACHE_MAX:
        _point_cache.pop(next(iter(_point_cache)))
    _point_cache[ckey] = (loc, display)
    return loc, display


_FALLBACK_CODES = ("error", "timeout", "quota", "no_key", "auth")


def geocode(address: str) -> Location:
    """Kakao lookup; on transient failure fall back to the demo cache (docs 5.1)."""
    try:
        return geocode_live(address)
    except GeocodeError as exc:
        if exc.code in _FALLBACK_CODES:
            from . import demo_cache
            loc = demo_cache.load(address)
            if loc is not None:
                return loc
        raise


_TAIL = re.compile(r"\s*[(,].*$")


def trim_address_tail(query: str) -> str:
    """Drop a trailing '(dong, building)' or ', 101호' part, e.g. '가상로 12, 1층 (샘플동)' -> '가상로 12'."""
    return _TAIL.sub("", query).strip()


def geocode_live(address: str) -> Location:
    key = os.environ.get("KAKAO_REST_KEY")
    if not key:
        raise GeocodeError("no_key")
    query = _WS.sub(" ", address or "").strip()
    if not query:
        raise GeocodeError("not_found")
    hit = _cache.get(query)
    if hit is not None:
        return hit

    deadline = time.monotonic() + TOTAL_BUDGET
    data = _get("search/address.json", {"query": query, "size": 1}, key, deadline)
    docs = data.get("documents") or []
    if not docs:
        short = trim_address_tail(query)
        if short and short != query:
            data = _get("search/address.json", {"query": short, "size": 1}, key, deadline)
            docs = data.get("documents") or []
    if not docs:
        raise GeocodeError("not_found")
    loc, coord = parse_document(docs[0])
    if coord is not None:
        try:
            code, name = _region_h(coord[0], coord[1], key, deadline)
            loc = dataclasses.replace(loc, dong_code=code, dong_name=loc.dong_name or name)
        except GeocodeError:
            pass  # sales panel falls back to "unmapped"; history still works
    if len(_cache) >= _CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[query] = loc
    return loc
