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
_MODULES = ("core", "core.pipeline", "core.validation", "core.geocode", "core.report", "core.tier")


def _load_backend():
    """(함수 dict, 가짜 사용 여부). core 에 필요한 이름이 다 있어야 진짜로 본다.

    SITE_FAKE_BACKEND=1 이면 core 가 있어도 가짜를 쓴다 (화면 테스트가 카카오를 부르지 않게).
    """
    found: dict[str, Any] = {}
    if os.environ.get("SITE_FAKE_BACKEND") == "1":
        from app import fake_result as fk
        return {n: getattr(fk, n) for n in _NAMES}, True
    for mod_name in _MODULES:
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        for n in _NAMES:
            if n not in found and callable(getattr(mod, n, None)):
                found[n] = getattr(mod, n)
    if all(n in found for n in _NAMES):
        return found, False
    from app import fake_result as fk
    return {n: getattr(fk, n) for n in _NAMES}, True


_FUNCS, USING_FAKE = _load_backend()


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
