"""발표일 장애 리허설: python -m core.rehearsal [--addresses data/demo_addresses.txt]

카카오·Groq 키가 없고 네트워크가 막힌 상태를 이 프로세스 안에서 흉내 낸다.
데모 주소마다 validate_input -> geocode(데모 캐시 폴백) -> run -> apply_tier(member, guest) -> render_report(일반·시연)을
돌리고, 항목당 한 줄("데모 k: OK" / "데모 k: FAIL <코드>")만 출력한다. 주소·상호·키 값은 출력하지 않는다.
키 파일은 읽지 않는다(load_runtime_keys 대상 경로를 없는 경로로 돌린다). 종료 코드: 0 전부 OK, 1 FAIL 있음, 2 사용법 오류.
"""
from __future__ import annotations

import argparse
import contextlib
import math
import os
import re
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ADDRESSES = ROOT / "data" / "demo_addresses.txt"
KEY_NAMES = ("KAKAO_REST_KEY", "GROQ_API_KEY", "KAKAO_JS_KEY")
_FORBIDDEN_WORDS = KEY_NAMES + ("KAKAO", "GROQ", "상호")
_YEAR_RE = re.compile(r"(?:19|20)\d\d년\s*(?:이후|개업|부터)|(?:19|20)\d\d\s*[~\-]\s*(?:19|20)\d\d")


class NetworkBlocked(OSError):
    """리허설 중 바깥으로 나가려 한 호출."""


class _NetGuard:
    def __init__(self) -> None:
        self.attempts = 0


@contextlib.contextmanager
def offline_env():
    """키 제거 + 네트워크 차단. 끝나면 되돌린다. yield: 차단 시도 수를 세는 _NetGuard."""
    import requests

    from . import keyfile

    guard = _NetGuard()
    saved_env = {k: os.environ.pop(k) for k in KEY_NAMES if k in os.environ}
    saved_file = keyfile.DEFAULT_FILE
    keyfile.DEFAULT_FILE = ROOT / "data" / "_rehearsal_no_such_file"  # load_runtime_keys가 아무것도 읽지 않게

    def _block(*_a, **_k):
        guard.attempts += 1
        raise NetworkBlocked("blocked")

    patches = [(socket.socket, "connect", socket.socket.connect),
               (socket, "create_connection", socket.create_connection),
               (socket, "getaddrinfo", socket.getaddrinfo),
               (requests.sessions.Session, "request", requests.sessions.Session.request)]
    try:
        for obj, name, _ in patches:
            setattr(obj, name, _block)
        yield guard
    finally:
        for obj, name, orig in patches:
            setattr(obj, name, orig)
        keyfile.DEFAULT_FILE = saved_file
        for k, v in saved_env.items():
            os.environ[k] = v


def load_addresses(path: Path) -> list[str]:
    from . import demo_cache

    data_root = (ROOT / "data").resolve()
    p = Path(path).resolve()
    if data_root not in p.parents:
        raise ValueError("path_outside_data")
    if not p.is_file():
        raise FileNotFoundError("no_file")
    lines = [demo_cache.normalize_address(x) for x in p.read_text(encoding="utf-8-sig").splitlines()]
    return [x for x in lines if x and not x.startswith("#")]


def cache_locations() -> list:
    """주소 파일이 없을 때: 데모 캐시 파일 자체에서 Location을 읽는다(주소 없음, 지오코딩 단계 생략)."""
    import json

    from . import demo_cache
    from .types import Location

    out = []
    d = demo_cache.cache_dir()
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if demo_cache._valid(data):
            out.append(Location(**{k: data.get(k) for k in demo_cache._FIELDS}))
    return out


def _text(report) -> str:
    return "\n".join(line for s in report.sections for line in (s.title, *s.lines))


def _text_problems(text: str, tag: str) -> list[str]:
    return [f"{tag}_word" for w in _FORBIDDEN_WORDS if w in text][:1]


def check_item(address: str | None, loc_override, floor: int, area: float, industry: str) -> list[str]:
    """한 데모 항목을 끝까지 돌려 문제 코드 목록을 돌려준다(빈 목록 = OK)."""
    from . import apply_tier, geocode, render_report, run, validate_input

    probs: list[str] = []
    try:
        if address is not None:
            query = validate_input({"address": address, "floor": floor, "area": area, "industry": industry,
                                    "franchise": False, "tier": "member"})
            loc = geocode(query.address)  # 키 없음 -> 데모 캐시 폴백
        else:
            query = validate_input({"address": "데모", "floor": floor, "area": area, "industry": industry,
                                    "franchise": False, "tier": "member"})
            loc = loc_override
        full = run(query, loc)
    except Exception as exc:
        return [getattr(exc, "code", None) or type(exc).__name__]

    if full.errors:
        probs.append("errors:" + "+".join(full.errors))
    c = full.cohort
    if c is None or not c.n or not math.isfinite(c.rate_2y):
        probs.append("no_cohort")
    if full.risk is None or not full.risk.grade:
        probs.append("no_grade")
    if full.history is None:
        probs.append("no_history")

    for tier in ("member", "guest"):
        try:
            shown = apply_tier(full, tier)
            for demo in (False, True):
                rep = render_report(shown, demo_mode=demo)
                tag = f"{tier}{'_demo' if demo else ''}"
                if not any(s.key == "history" and s.lines for s in rep.sections):
                    probs.append(f"{tag}_no_history_section")
                text = _text(rep)
                probs += _text_problems(text, tag)
                if demo:
                    if _YEAR_RE.search(text):
                        probs.append(f"{tag}_year")
                    parts = (loc.road_key or "").split("|")
                    if len(parts) == 3:
                        no = parts[2].split("-")[0]
                        if no not in ("", "0") and f"{parts[1]} {no}" in text:
                            probs.append(f"{tag}_house_no")
                    if loc.dong_name and loc.dong_name in text:
                        probs.append(f"{tag}_dong")
        except Exception as exc:
            probs.append(f"{tier}_{type(exc).__name__}")
    return probs


def check_artifacts() -> list[str]:
    from .artifacts import data_dir, get_artifacts
    from .types import ArtifactError

    try:
        art = get_artifacts()  # manifest·sha256 검증, sklearn major.minor 검사, 모델 로드 포함
    except ArtifactError as exc:
        return ["artifact_" + (str(exc).split(":")[0] or "load")]
    except Exception as exc:
        return ["artifact_" + type(exc).__name__]
    probs = [f"artifact_{e}" for e in art.errors]
    if art.model is None and "artifact_model_load_failed" not in probs:
        probs.append("artifact_no_model")
    if not data_dir().is_dir():
        probs.append("artifact_no_dir")
    return probs


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="python -m core.rehearsal", description="발표일 장애 리허설(키 없음·네트워크 차단)")
    ap.add_argument("--addresses", help=f"주소 한 줄씩(data/ 아래). 기본 data/{DEFAULT_ADDRESSES.name}")
    ap.add_argument("--industry", default="한식")
    ap.add_argument("--floor", type=int, default=1)
    ap.add_argument("--area", type=float, default=30.0)
    args = ap.parse_args(argv)

    path = Path(args.addresses) if args.addresses else DEFAULT_ADDRESSES
    items: list[tuple[str | None, object]] = []
    source = "주소 파일"
    try:
        items = [(a, None) for a in load_addresses(path)]
    except ValueError:
        print("오류: 주소 파일은 data/ 아래에 두세요.", file=sys.stderr)
        return 2
    except FileNotFoundError:
        if args.addresses:
            print("오류: 주소 파일이 없습니다.", file=sys.stderr)
            return 2
        source = "데모 캐시 파일(주소 없음, 지오코딩 생략)"
        items = [(None, loc) for loc in cache_locations()]
    if not items:
        print("오류: 점검할 데모 항목이 없습니다.", file=sys.stderr)
        return 2

    t0 = time.perf_counter()
    fails = 0
    with offline_env() as guard:
        print(f"입력: {source}, {len(items)}건. 키 제거·네트워크 차단 상태.")
        ap_probs = check_artifacts()
        print("산출물·모델: " + ("OK" if not ap_probs else "FAIL " + ",".join(ap_probs)))
        fails += bool(ap_probs)
        for k, (addr, loc) in enumerate(items, 1):
            t = time.perf_counter()
            probs = check_item(addr, loc, args.floor, args.area, args.industry)
            dt = time.perf_counter() - t
            print(f"데모 {k}: " + ("OK" if not probs else "FAIL " + ",".join(probs)) + f" ({dt:.2f}초)")
            fails += bool(probs)
        attempts = guard.attempts
    if attempts:
        print(f"네트워크 시도 {attempts}회 감지: FAIL net_attempt")
        fails += 1
    print(f"요약: 항목 {len(items)}건 중 FAIL {fails}건 (산출물 포함), 네트워크 시도 {attempts}회, "
          f"총 {time.perf_counter() - t0:.2f}초")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
