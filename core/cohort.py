"""Same-condition cell lookup (업종 x 면적 구간 x 지상/지하)."""
from __future__ import annotations

import pandas as pd

from .types import AREA_BINS, INDUSTRIES, AreaRate, Cohort, IndustryRate

SMALL_N = 30
TIMING_MIN_AT_RISK = 100


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 95% interval for k/n as fractions (0..1)."""
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def area_bin(area: float) -> str:
    """Lower bound inclusive: 33.0 -> '33~50'."""
    if area < 20:
        return "<20"
    if area < 33:
        return "20~33"
    if area < 50:
        return "33~50"
    if area < 100:
        return "50~100"
    return "100+"


def find_cell(table: pd.DataFrame, industry: str, area: float, floor: int):
    """Return the table row (Series) or None."""
    under = floor < 0
    sub = table[(table["industry"] == industry) & (table["area_bin"] == area_bin(area))
                & (table["underground"] == under)]
    return None if sub.empty else sub.iloc[0]


def build_cohort(row, overall_rate_2y: float) -> Cohort:
    n = int(row["n"])
    timing = None
    if int(row["at_risk_36"]) >= TIMING_MIN_AT_RISK and row["timing"] is not None:
        timing = tuple(float(x) for x in row["timing"])
    return Cohort(
        industry=row["industry"], area_bin=row["area_bin"], underground=bool(row["underground"]),
        n=n, rate_2y=float(row["rate_2y"]), overall_rate_2y=float(overall_rate_2y),
        small_sample=n < SMALL_N,
        survival={12: float(row["km_12"]), 24: float(row["km_24"]), 36: float(row["km_36"])},
        timing=timing)


def build_by_area(table: pd.DataFrame, industry: str, area: float, floor: int) -> tuple[AreaRate, ...]:
    """Past observed 2y closure rate per area bin (same industry, same above/below ground). Always 5 items."""
    under = floor < 0
    sub = table[(table["industry"] == industry) & (table["underground"] == under)]
    mine = area_bin(area)
    out = []
    for b in AREA_BINS:
        r = sub[sub["area_bin"] == b]
        n = 0 if r.empty else int(r.iloc[0]["n"])
        rate = float(r.iloc[0]["rate_2y"]) if n >= SMALL_N else None
        out.append(AreaRate(b, n, rate, b == mine))
    return tuple(out)


def build_by_industry(table: pd.DataFrame, industry: str, area: float, floor: int) -> tuple[IndustryRate, ...]:
    """Past observed 2y closure rate per industry (same area bin, same above/below ground). Always 7 items, INDUSTRIES order."""
    under = floor < 0
    sub = table[(table["area_bin"] == area_bin(area)) & (table["underground"] == under)]
    out = []
    for ind in INDUSTRIES:
        r = sub[sub["industry"] == ind]
        n = 0 if r.empty else int(r.iloc[0]["n"])
        rate = float(r.iloc[0]["rate_2y"]) if n >= SMALL_N else None
        lo = hi = None
        if rate is not None:
            lo, hi = wilson(round(rate * n), n)
        out.append(IndustryRate(ind, n, rate, ind == industry, lo, hi))
    return tuple(out)
