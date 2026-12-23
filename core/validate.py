"""Single input-validation boundary shared by form, MCP and Groq (docs 5.6)."""
from __future__ import annotations

import math
import re

from .types import INDUSTRIES, TIERS, InputError, SiteQuery

_WS = re.compile("[\t\r\n\u2028\u2029]")
_CTRL = re.compile("[\x00-\x1f\x7f-\x9f]")


def _number(value, field: str, code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(code, field)
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        raise InputError(code, field)
    return value


def clean_address(address) -> str:
    if not isinstance(address, str):
        raise InputError("address_empty", "address")
    address = _CTRL.sub("", _WS.sub(" ", address)).strip()
    if not address:
        raise InputError("address_empty", "address")
    if len(address) > 100:
        raise InputError("address_too_long", "address")
    return address


def check_floor(value) -> int:
    floor = _number(value, "floor", "floor_out_of_range")
    if floor != int(floor) or int(floor) == 0 or not -3 <= floor <= 20:
        raise InputError("floor_out_of_range", "floor")
    return int(floor)


def check_area(value) -> float:
    area = _number(value, "area", "area_out_of_range")
    if not 5 <= area <= 1000:
        raise InputError("area_out_of_range", "area")
    return area


def check_industry(industry) -> str:
    if not isinstance(industry, str) or industry not in INDUSTRIES:
        raise InputError("unknown_industry", "industry")
    return industry


def check_franchise(franchise) -> bool:
    if not isinstance(franchise, bool):
        raise InputError("bad_franchise", "franchise")
    return franchise


def validate_input(raw: dict) -> SiteQuery:
    """Per-field checks above are also used one by one for Groq form-fill values (core/freeform.py)."""
    if not isinstance(raw, dict):
        raise InputError("bad_input", "raw")
    address = clean_address(raw.get("address"))
    floor = check_floor(raw.get("floor"))
    area = check_area(raw.get("area"))
    industry = check_industry(raw.get("industry"))
    franchise = check_franchise(raw.get("franchise"))
    tier = raw.get("tier", "guest")
    if not isinstance(tier, str) or tier not in TIERS:
        raise InputError("bad_tier", "tier")
    return SiteQuery(address=address, floor=floor, area=area, industry=industry,
                     franchise=franchise, tier=tier)
