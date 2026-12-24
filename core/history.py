"""Online unit (호실) judgement, docs/기획서 3.2 four-step rule."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pandas as pd

from .types import HistoryEntry, OpenBusiness, SpotHistory

MONTH_DAYS = 30.44
AREA_TOL = 0.15
MEAN_FROM, MEAN_TO = 2015, 2024
# 연결 정밀도(30건 대조) 90% 미만이면 False로 바꿔 교체 수 표시를 끈다 (기획서 3.2 판정 5).
SHOW_OPERATOR_CHANGES = True
TENURE_BINS = ("lt1y", "1to3y", "ge3y")
TENURE_MIN_CHANGES = 3


def _to_date(v) -> date | None:
    if v is None or (not isinstance(v, date) and pd.isna(v)):
        return None
    return pd.Timestamp(v).date()


def _op_int(v) -> int | None:
    """pandas Int64 NA / float NaN / None -> None, otherwise int."""
    if v is None or pd.isna(v):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def _op_str(v) -> str | None:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    return str(v)


OPEN_LIST_MAX = 5  # 12/23: 영업 중 여러 곳이면 가게별 목록, 최대 5곳


def _operator_fields(level: str, group: list[dict]) -> dict:
    """Fill operator fields for spot/floor judgement with exactly one open license in scope.

    Building judgement too, but only when that open license is the building's only record
    (no floor info, nothing else in the building), so the count cannot belong to another business.
    """
    if level == "building" and not (len(group) == 1 and group[0]["is_open"]):
        return {}
    if level not in ("spot", "floor", "building"):
        return {}
    opens = [r for r in group if r["is_open"]]
    if not opens:
        return {}
    if not SHOW_OPERATOR_CHANGES:
        return {"operator_info": "hidden", "operator_scope": level}
    if len(opens) != 1:  # several open licenses: no rule in interfaces -> not filled
        return {}
    r = opens[0]
    if r["op_info"] == "ambiguous":
        return {"operator_info": "ambiguous", "operator_scope": level}
    if r["op_info"] == "none":  # open license without any MFDS change record link
        return {"operator_info": "unlinked", "operator_scope": level}
    if r["op_info"] != "matched" or r["op_changes"] is None:
        return {}
    n = r["op_changes"]
    sure = r["op_sure"]
    if sure is not None:
        sure = min(sure, n)
    tenure = r["op_bin"] if n >= TENURE_MIN_CHANGES and r["op_bin"] in TENURE_BINS else None
    seq = tuple(r["op_seq"].split(",")) if r.get("op_seq") else ()
    seq = seq if len(seq) == n and all(b in TENURE_BINS for b in seq) else None
    return {"operator_info": "matched", "n_operator_changes": n,
            "n_operator_changes_sure": sure, "operator_tenure_bin": tenure,
            "operator_tenures": seq or None, "operator_scope": level, **_operator_years(r, n)}


def _operator_years(r: dict, n: int) -> dict:
    """연도 n+1개, 확실 여부 n개가 맞을 때만 채운다."""
    try:
        years = tuple(int(y) for y in (r.get("op_years") or "").split(",") if y)
        sure = tuple(s == "1" for s in (r.get("op_sure_seq") or "").split(",") if s)
    except ValueError:
        return {}
    if n < 1 or len(years) != n + 1 or len(sure) != n or list(years) != sorted(years):
        return {}
    return {"operator_years": years, "operator_sure": sure}


def _rec(row) -> dict:
    floors = row["floors"]
    area = row["area"]
    return {
        "floors": [int(f) for f in (floors if floors is not None else [])],
        "area": None if area is None or pd.isna(area) else float(area),
        "industry": row["industry"],
        "open": _to_date(row["open_date"]),
        "close": _to_date(row["close_date"]),
        "is_open": bool(row["is_open"]),
        "op_info": _op_str(row.get("op_info")),
        "op_changes": _op_int(row.get("op_changes")),
        "op_sure": _op_int(row.get("op_changes_sure")),
        "op_bin": _op_str(row.get("op_tenure_bin")),
        "op_seq": _op_str(row.get("op_tenures")),
        "op_years": _op_str(row.get("op_years")),
        "op_sure_seq": _op_str(row.get("op_sure_seq")),
    }


def _overlap(recs: list[dict], today: date | None = None) -> bool:
    """Any two records overlap in time. Open businesses end today (12/23: includes 2+ open)."""
    today = today or date.today()
    spans = [(r["open"], r["close"] if (not r["is_open"] and r["close"]) else today)
             for r in recs if r["open"] and (r["is_open"] or r["close"])]
    for i, (ao, ac) in enumerate(spans):
        for bo, bc in spans[i + 1:]:
            if ao < bc and bo < ac:
                return True
    return False


def _label(i: int) -> str:
    return f"업소 {chr(ord('A') + i)}" if i < 26 else f"업소 {i + 1}"


def _months(r: dict) -> float:
    return (r["close"] - r["open"]).days / MONTH_DAYS


def _summarize(level: str, group: list[dict], baseline: float) -> SpotHistory:
    closed = sorted((r for r in group if not r["is_open"] and r["close"] and r["open"]),
                    key=lambda r: (r["open"], r["close"]))
    has_open = any(r["is_open"] for r in group)
    opens = [r for r in group if r["is_open"]]
    sole = level == "building" and len(group) == 1 and len(opens) == 1
    open_industry = opens[0]["industry"] if (level in ("spot", "floor") and len(opens) == 1) or sole else None
    floor_areas = None
    if level == "floor":
        floor_areas = tuple(sorted({round(r["area"], 1) for r in group if r["area"] is not None})[:5])
    open_businesses = n_open = None
    if level in ("spot", "floor") and len(opens) >= 2 and SHOW_OPERATOR_CHANGES:
        n_open = len(opens)
        open_businesses = tuple(
            OpenBusiness(None if r["area"] is None else round(r["area"], 1), r["industry"],
                         r["op_changes"] if r["op_info"] == "matched" and r["op_changes"] is not None else None)
            for r in sorted(opens, key=lambda r: (r["area"] is None, r["area"] or 0))[:OPEN_LIST_MAX])
    building_floors = None
    if level == "building":
        building_floors = tuple(sorted({int(f) for r in group for f in r["floors"]})[:8]) or None
    pool = [_months(r) for r in closed if MEAN_FROM <= r["open"].year <= MEAN_TO]
    entries = tuple(
        HistoryEntry(_label(i), r["industry"], f"{r['open']:%Y-%m}", f"{r['close']:%Y-%m}",
                     round(_months(r), 1))
        for i, r in enumerate(closed))
    return SpotHistory(
        level=level, n_closed=len(closed),
        mean_months=round(sum(pool) / len(pool), 1) if pool else None,
        baseline_months=baseline,
        since_year=min(r["open"].year for r in closed) if closed else None,
        has_open_business=has_open, entries=entries, open_industry=open_industry,
        floor_areas=floor_areas, building_floors=building_floors, open_businesses=open_businesses,
        n_open=n_open, **_operator_fields(level, group))


NO_FLOOR_YEAR = 2010


def _no_floor_counts(spots: pd.DataFrame, road_key: str, jibun_key: str) -> dict:
    """3.10: 같은 건물(road_key, road_key 없는 기록은 jibun_key)의 층 정보 없는 폐업 기록 수. 0이면 None."""
    mask = pd.Series(False, index=spots.index)
    if road_key:
        mask |= spots["road_key"] == road_key
    if jibun_key:
        rk = spots["road_key"]
        mask |= (rk.isna() | (rk == "")) & (spots["jibun_key"] == jibun_key)
    n = m = 0
    for _, row in spots[mask].iterrows():
        floors = row["floors"]
        if bool(row["is_open"]) or (floors is not None and len(floors) > 0):
            continue
        n += 1
        od = _to_date(row["open_date"])
        if od is not None and od.year < NO_FLOOR_YEAR:
            m += 1
    return {"no_floor_closed": n or None, "no_floor_closed_before_2010": m or None}


def judge(spots: pd.DataFrame, road_key: str, jibun_key: str, floor: int, area: float,
          baseline_months: float) -> SpotHistory:
    """Rules 1-4 of 기획서 3.2 plus 3.10 no-floor counts."""
    h = _judge(spots, road_key, jibun_key, floor, area, baseline_months)
    if h.level in ("spot", "floor", "building"):
        h = replace(h, **_no_floor_counts(spots, road_key, jibun_key))
    return h


def _judge(spots: pd.DataFrame, road_key: str, jibun_key: str, floor: int, area: float,
           baseline_months: float) -> SpotHistory:
    """Rules 1-4 of 기획서 3.2. Area basis is the user input area."""
    # rule 1: same (road key, floor); fallback to jibun key
    cands: list[dict] = []
    for col, key in (("road_key", road_key), ("jibun_key", jibun_key)):
        if not key:
            continue
        sub = spots[spots[col] == key]
        cands = [r for r in map(_rec, (row for _, row in sub.iterrows())) if floor in r["floors"]]
        if cands:
            break
    if cands:
        matched = [r for r in cands if r["area"] is not None and abs(r["area"] - area) <= area * AREA_TOL + 1e-9]
        unknown = [r for r in cands if r["area"] is None]
        # rule 2: only area-matched go to the unit; rule 3: overlap lowers to floor level.
        # 12/22: same-floor candidates never fall to building, even if no area matches.
        if matched and not _overlap(matched):
            return _summarize("spot", matched, baseline_months)
        return _summarize("floor", cands, baseline_months)
    # building level: same building, any floor
    for col, key in (("road_key", road_key), ("jibun_key", jibun_key)):
        if not key:
            continue
        sub = spots[spots[col] == key]
        if len(sub):
            return _summarize("building", [_rec(r) for _, r in sub.iterrows()], baseline_months)
    return SpotHistory("none", 0, None, baseline_months, None, False, ())
