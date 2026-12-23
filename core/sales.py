"""Sales reference panel: lookup only in sales_dong.parquet (not used by the model)."""
from __future__ import annotations

import pandas as pd

from .types import Sales

MIN_STORES = 3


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
    return Sales("ok", name, float(value), row["period"])
