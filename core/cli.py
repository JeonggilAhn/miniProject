"""CLI: python -m core.cli report|history (docs/interfaces.md section 5).

Output is codes, numbers and template sentences only. Exit codes: 0 ok, 2 input error, 3 address error,
4 artifact/internal error. Error messages carry codes only (no keys, no raw responses).
"""
from __future__ import annotations

import argparse
import json
import sys

from . import (ArtifactError, GeocodeError, InputError, apply_tier, geocode, load_runtime_keys,
               render_report, run, validate_input)
from .pipeline import HISTORY_CAVEAT, OPERATOR_NOTE
from .types import INDUSTRIES, SiteResult, SpotHistory


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m core.cli", description="서울 음식점·카페 자리 분석")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("report", "history"):
        s = sub.add_parser(name)
        s.add_argument("--input-file", help="입력 JSON 파일(- 이면 stdin). 셸 인자 대신 쓴다 (skill 기본)")
        s.add_argument("--address")
        s.add_argument("--floor", type=float, help="지상 1, 지하 -1")
        s.add_argument("--area", type=float, help="전용면적 ㎡")
        s.add_argument("--json", action="store_true")
        s.add_argument("--demo", action="store_true")
        if name == "report":
            s.add_argument("--industry", help="/".join(INDUSTRIES))
            s.add_argument("--franchise", action="store_true")
            s.add_argument("--tier", default="member", choices=("member", "guest"))
        else:
            s.add_argument("--industry", default="한식")
            s.add_argument("--franchise", action="store_true")
    return p


def _fail(code: str, kind: str, exit_code: int, as_json: bool, field: str | None = None) -> int:
    if as_json:
        err = {"kind": kind, "code": code}
        if field:
            err["field"] = field
        print(json.dumps({"error": err}, ensure_ascii=False))
    else:
        print(f"오류[{kind}] {code}" + (f" ({field})" if field else ""), file=sys.stderr)
    return exit_code


def _history_dict(h: SpotHistory, demo: bool = False) -> dict:
    """demo=True: years are dropped (order only), so an audience cannot pin down the shop (12/23 security review)."""
    entries = None
    if h.entries is not None:
        entries = [{"industry": e.industry,
                    "open_year": None if demo or not e.open_ym else int(e.open_ym[:4]),
                    "months": round(e.months)} for e in h.entries]
    years = list(h.operator_years) if h.operator_years else None
    return {
        "level": h.level, "n_closed": h.n_closed,
        "mean_months": h.mean_months, "baseline_months": h.baseline_months,
        "since_year": None if demo else h.since_year, "has_open_business": h.has_open_business,
        "n_operator_changes": h.n_operator_changes,
        "n_operators": len(years) if years else None,
        "operator_years": None if demo else years,
        "entries": entries,
        "n_open": h.n_open,
        "no_floor_closed": h.no_floor_closed,
        "no_floor_closed_before_2010": h.no_floor_closed_before_2010,
        # 12/24 H2: 시연 모드는 가게별 면적·업종·교체 수를 내보내지 않는다(곳 수는 n_open)
        "open_businesses": (None if demo or not h.open_businesses else
                            [{"area": b.area, "industry": b.industry, "n_changes": b.n_changes}
                             for b in h.open_businesses]),
        "notice": " ".join((HISTORY_CAVEAT,) + ((OPERATOR_NOTE,) if h.n_operator_changes else ())),
    }


_INPUT_KEYS = ("address", "floor", "area", "industry", "franchise", "demo", "tier")


def _merge_input_file(args) -> None:
    """Read --input-file JSON (or stdin for '-') into args. Unknown keys are ignored; values still go
    through validate_input. Keeps the address out of the shell command line (12/23 security review M1)."""
    if not args.input_file:
        return
    if args.input_file == "-":
        text = sys.stdin.read()
    else:
        from pathlib import Path
        text = Path(args.input_file).read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise InputError("bad_input_file", "input_file")
    if "demo" in data and not isinstance(data["demo"], bool):
        raise InputError("bad_demo", "demo")
    for k in _INPUT_KEYS:
        if k in data and hasattr(args, k):
            setattr(args, k, data[k])


def _execute(args) -> SiteResult:
    for name in ("address", "floor", "area", "industry"):
        if getattr(args, name, None) in (None, ""):
            raise InputError("missing", name)
    tier = args.tier if args.cmd == "report" else "member"
    raw = {"address": args.address, "floor": args.floor, "area": args.area,
           "industry": args.industry, "franchise": args.franchise, "tier": tier}
    query = validate_input(raw)
    loc = geocode(query.address)
    return run(query, loc)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = _parser().parse_args(argv)  # argparse errors exit with 2
    as_json = bool(args.json)
    try:
        load_runtime_keys()
        try:
            _merge_input_file(args)
        except InputError:
            raise
        except (OSError, ValueError):
            return _fail("input_file_error", "input", 2, as_json, "input_file")
        result = _execute(args)
        if args.cmd == "history":
            if result.history is None:
                return _fail("history_failed", "artifact", 4, as_json)
            h = apply_tier(result, "member").history
            data = _history_dict(h, demo=bool(args.demo))
            if as_json:
                print(json.dumps(data, ensure_ascii=False))
            else:
                print("호실 이력 요약")
                for k, v in data.items():
                    if k != "entries":
                        print(f"- {k}: {v}")
                for e in data["entries"] or []:
                    when = f"{e['open_year']}년 개업, " if e["open_year"] else ""
                    print(f"- 폐업 업소: {e['industry']}, {when}{e['months']}개월")
            return 0
        shown = apply_tier(result, args.tier)
        report = render_report(shown, demo_mode=bool(args.demo))
        if as_json:
            out = {"sections": [{"key": s.key, "title": s.title, "lines": list(s.lines)} for s in report.sections],
                   "tier": shown.tier, "errors": list(shown.errors)}
            print(json.dumps(out, ensure_ascii=False))
        else:
            for s in report.sections:
                print(f"[{s.title}]")
                for line in s.lines:
                    print(line)
                print()
            if shown.errors:
                print("일부 항목을 불러오지 못했습니다: " + ", ".join(shown.errors))
        return 0
    except InputError as exc:
        return _fail(exc.code, "input", 2, as_json, exc.field)
    except GeocodeError as exc:
        return _fail(exc.code, "geocode", 3, as_json)
    except ArtifactError:
        return _fail("artifact_error", "artifact", 4, as_json)
    except Exception as exc:
        return _fail(type(exc).__name__, "internal", 4, as_json)


if __name__ == "__main__":
    sys.exit(main())
