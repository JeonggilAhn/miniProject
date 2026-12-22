"""Online unit (호실) judgement, docs/기획서 3.2 four-step rule."""
from __future__ import annotations

from datetime import date

import pandas as pd

from .types import HistoryEntry, SpotHistory

MONTH_DAYS = 30.44
AREA_TOL = 0.15
MEAN_FROM, MEAN_TO = 2015, 2024


def _to_date(v) -> date | None:
    if v is None or (not isinstance(v, date) and pd.isna(v)):
        return None
    return pd.Timestamp(v).date()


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
    }


def _overlap(closed: list[dict]) -> bool:
    for i, a in enumerate(closed):
        for b in closed[i + 1:]:
            if a["open"] < b["close"] and b["open"] < a["close"]:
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
        has_open_business=has_open, entries=entries)


def judge(spots: pd.DataFrame, road_key: str, jibun_key: str, floor: int, area: float,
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
        lo, hi = area * (1 - AREA_TOL), area * (1 + AREA_TOL)
        matched = [r for r in cands if r["area"] is not None and lo <= r["area"] <= hi]
        unknown = [r for r in cands if r["area"] is None]
        if matched or unknown:
            # rule 2: only area-matched go to the unit; rule 3: overlap lowers to floor level
            closed_m = [r for r in matched if not r["is_open"] and r["close"]]
            if matched and not _overlap(closed_m):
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
