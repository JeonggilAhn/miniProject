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
