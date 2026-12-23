"""core 호출은 이 파일 한 곳에서만 한다.

core 가 import 되면 validate_input -> geocode -> run -> apply_tier -> render_report 를 부르고,
아직 없으면 app/fake_result.py 의 가짜 결과를 쓴다 (12/23에 가짜 삭제).
예외는 화면이 멈추지 않도록 Outcome 의 상태 코드로 바꾼다. 입력 원문은 기록하지 않는다.
"""
from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any, Optional

_NAMES = ("validate_input", "geocode", "run", "apply_tier", "render_report")
_OPTIONAL = ("geocode_point", "map_js_key", "parse_freeform", "freeform_available")
_MODULES = ("core", "core.pipeline", "core.geocode", "core.freeform")


def _load_backend():
    """(함수 dict, 가짜 사용 여부). core 에 필요한 이름이 다 있어야 진짜로 본다.

    SITE_FAKE_BACKEND=1 이면 core 가 있어도 가짜를 쓴다 (화면 테스트가 카카오를 부르지 않게).
    """
    found: dict[str, Any] = {}
    if os.environ.get("SITE_FAKE_BACKEND") == "1":
        from app import fake_result as fk
        return {n: getattr(fk, n) for n in _NAMES + _OPTIONAL}, True
    for mod_name in _MODULES:
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        for n in _NAMES + _OPTIONAL:
            if n not in found and callable(getattr(mod, n, None)):
                found[n] = getattr(mod, n)
    if all(n in found for n in _NAMES):
        return found, False
    # 12/23 CTO: core 를 못 불러오면 가짜로 넘어가지 않는다 (다른 conda 환경에서 가짜 숫자가 뜬 사고).
    missing = [n for n in _NAMES if n not in found]
    raise ImportError("core backend unavailable: " + ", ".join(missing))
    from app import fake_result as fk  # noqa: unreachable, kept for reference
    funcs = {n: getattr(fk, n) for n in _NAMES}
    for n in _OPTIONAL:  # 지도 함수만 진짜가 있으면 그대로 쓴다
        if n in found:
            funcs[n] = found[n]
    return funcs, True


_FUNCS, USING_FAKE = _load_backend()
MAP_AVAILABLE = "geocode_point" in _FUNCS


def get_map_js_key() -> Optional[str]:
    """카카오맵 JS 키. 없거나 오류면 None (예외를 던지지 않는다)."""
    fn = _FUNCS.get("map_js_key")
    if fn is None:
        return None
    try:
        key = fn()
        return key if isinstance(key, str) and key.strip() else None
    except Exception:
        return None


@dataclass(frozen=True)
class FillResult:
    status: str                 # ok | error
    fill: Any = None            # FormFill
    code: Optional[str] = None  # FreeformError.code 또는 "error"


def freeform_available() -> bool:
    """문장 입력을 쓸 수 있나. 함수가 없거나 오류면 False (예외를 던지지 않는다)."""
    fn = _FUNCS.get("freeform_available")
    if fn is None or _FUNCS.get("parse_freeform") is None:
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def fill_from_text(text: str) -> FillResult:
    """문장 -> FormFill. 예외를 던지지 않는다. 문장은 기록하지 않는다."""
    fn = _FUNCS.get("parse_freeform")
    if fn is None:
        return FillResult("error", code="error")
    try:
        return FillResult("ok", fill=fn(text))
    except Exception as e:  # 메시지는 문장이 섞일 수 있어 버리고 코드만 쓴다
        if type(e).__name__ == "FreeformError":
            return FillResult("error", code=getattr(e, "code", None) or "error")
        return FillResult("error", code="error")


@dataclass(frozen=True)
class Outcome:
    # ok | input_error | geocode_error | artifact_error | unexpected
    status: str
    result: Any = None      # apply_tier 이후 SiteResult
    report: Any = None
    code: Optional[str] = None
    field: Optional[str] = None


def analyze(raw: dict, tier: str = "member", demo_mode: bool = False) -> Outcome:
    """폼 값 -> Outcome. 예외를 던지지 않는다."""
    try:
        query = _FUNCS["validate_input"](raw)
        loc = _FUNCS["geocode"](query.address)
        result = _FUNCS["run"](query, loc)
        shown = _FUNCS["apply_tier"](result, tier)
        report = _FUNCS["render_report"](shown, demo_mode)
        return Outcome("ok", shown, report)
    except Exception as e:  # 이름으로 구분 (core 예외 클래스를 직접 import 하지 않음)
        kind = type(e).__name__
        if kind == "InputError":
            return Outcome("input_error", code=getattr(e, "code", None), field=getattr(e, "field", None))
        if kind == "GeocodeError":
            return Outcome("geocode_error", code=getattr(e, "code", None))
        if kind == "ArtifactError":
            return Outcome("artifact_error")
        return Outcome("unexpected", code=kind)  # 메시지는 입력 원문이 섞일 수 있어 버림


@dataclass(frozen=True)
class PointResult:
    status: str                 # ok | geocode_error | input_error | unexpected
    address: Optional[str] = None
    code: Optional[str] = None


def pick_point(lat: float, lng: float) -> PointResult:
    """지도 클릭 좌표 -> 표시용 주소. 예외를 던지지 않는다. 좌표는 기록하지 않는다."""
    fn = _FUNCS.get("geocode_point")
    if fn is None:
        return PointResult("unexpected", code="no_map")
    try:
        out = fn(lat, lng)
        addr = out[1] if isinstance(out, tuple) and len(out) >= 2 else None
        if not isinstance(addr, str) or not addr.strip():
            return PointResult("geocode_error", code="not_found")
        return PointResult("ok", address=addr.strip()[:100])
    except Exception as e:
        kind = type(e).__name__
        if kind == "GeocodeError":
            return PointResult("geocode_error", code=getattr(e, "code", None))
        if kind == "InputError":
            return PointResult("input_error", code="invalid_coord")
        return PointResult("unexpected", code=kind)
