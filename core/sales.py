"""Sales reference panel: lookup only in sales_dong.parquet (not used by the model)."""
from __future__ import annotations

import pandas as pd

from .types import Sales

MIN_STORES = 3   # privacy floor (12/21 security): fewer stores -> no value
FEW_STORES = 5   # 12/23: 3~4 stores -> shown with a "few stores" note


def lookup(sales: pd.DataFrame | None, dong_code: str | None, dong_name: str | None,
           industry: str) -> Sales:
    if sales is None:
        return Sales("error", dong_name, None, None)
    if not dong_code:
        return Sales("unmapped", dong_name, None, None)
    sub = sales[(sales["dong_code"] == dong_code) & (sales["industry"] == industry)]
    if sub.empty:
        return Sales("no_sales", dong_name, None, None)
    row = sub.iloc[0]
    name = row["dong_name"] or dong_name
    value = row["monthly_sales_per_store"]
    if int(row["min_stores"]) < MIN_STORES:
        return Sales("too_few", name, None, row["period"])
    if value is None or pd.isna(value):
        return Sales("no_sales", name, None, row["period"])
    value = float(value)
    peers = sales[(sales["industry"] == industry) & (sales["min_stores"] >= MIN_STORES)]["monthly_sales_per_store"].dropna()
    median = float(peers.median()) if len(peers) else None
    rank = int((peers > value).sum()) + 1 if len(peers) else None
    return Sales("ok", name, value, row["period"], int(row["min_stores"]), median, rank, len(peers) or None)


def lookup_area(sales: pd.DataFrame | None, sales_trdar: pd.DataFrame | None, trdar_map: pd.DataFrame | None,
                road_key: str | None, dong_code: str | None, dong_name: str | None, industry: str) -> Sales:
    """12/23: 상권 value first (road_key inside a 상권 with >= MIN_STORES), else the dong value.

    The dong result is kept as dong_monthly for a comparison line. Seoul median/rank are computed among
    상권 for a 상권 value and among dongs for a dong value (same unit only).
    """
    dong = lookup(sales, dong_code, dong_name, industry)
    if sales_trdar is None or trdar_map is None or not road_key:
        return dong
    hit = trdar_map[trdar_map["road_key"] == road_key]
    if hit.empty:
        return dong
    m = hit.iloc[0]
    sub = sales_trdar[(sales_trdar["trdar_cd"] == m["trdar_cd"]) & (sales_trdar["industry"] == industry)]
    if sub.empty:
        return dong
    row = sub.iloc[0]
    value = row["monthly_sales_per_store"]
    if int(row["min_stores"]) < FEW_STORES or value is None or pd.isna(value):  # 12/23: 상권은 5곳 이상만
        return dong
    value = float(value)
    peers = sales_trdar[(sales_trdar["industry"] == industry)
                        & (sales_trdar["min_stores"] >= MIN_STORES)]["monthly_sales_per_store"].dropna()
    median = float(peers.median()) if len(peers) else None
    rank = int((peers > value).sum()) + 1 if len(peers) else None
    return Sales("ok", dong.dong_name or dong_name, value, row["period"], int(row["min_stores"]), median, rank,
                 len(peers) or None, unit="trdar", area_name=str(m["trdar_name"]), area_type=str(m["trdar_type"]),
                 dong_monthly=dong.monthly_sales_per_store if dong.status == "ok" else None)
