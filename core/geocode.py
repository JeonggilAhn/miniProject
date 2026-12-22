"""Kakao Local address search -> Location. Memory cache only; raw responses never leave this module."""
from __future__ import annotations

import logging
import os
import re
import time

import requests

from .types import GeocodeError, Location

log = logging.getLogger("core.geocode")

_BASE = "https://dapi.kakao.com/v2/local"
CALL_TIMEOUT = 2.0
TOTAL_BUDGET = 3.0
_CACHE_MAX = 256
_cache: dict[str, Location] = {}
_WS = re.compile(r"\s+")


def clear_cache() -> None:
    _cache.clear()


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
    return Location(road_key, jibun_key, gu, dong_code, dong_name), need_coord


def _region_h(x: str, y: str, key: str, deadline: float) -> tuple[str | None, str | None]:
    data = _get("geo/coord2regioncode.json", {"x": x, "y": y, "input_coord": "WGS84"}, key, deadline)
    for doc in data.get("documents") or []:
        if doc.get("region_type") == "H":
            code = str(doc.get("code") or "")
            return (code[:8] if len(code) >= 8 else None), (doc.get("region_3depth_name") or None)
    return None, None


def geocode(address: str) -> Location:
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
        raise GeocodeError("not_found")
    loc, coord = parse_document(docs[0])
    if coord is not None:
        try:
            code, name = _region_h(coord[0], coord[1], key, deadline)
            loc = Location(loc.road_key, loc.jibun_key, loc.gu, code, loc.dong_name or name)
        except GeocodeError:
            pass  # sales panel falls back to "unmapped"; history still works
    if len(_cache) >= _CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[query] = loc
    return loc
