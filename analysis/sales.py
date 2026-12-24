"""매출 참고 표(sales_dong.parquet): 행정동 x 업종 점포당 월평균 추정 매출. 기획서 3.2 매출 참고 패널 규칙."""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

QUARTERS = [20253, 20254, 20261, 20262]
PERIOD = "2025Q3~2026Q2"
MIN_STORES = 3
MIN_MONTHLY_SALES = 1_000_000  # 점포당 월평균 추정 매출 하한(원). 미만이면 null
MONTHS_PER_QUARTER = 3 # 당월_매출_금액은 분기 합(source_checks.md)
# 서비스 업종 -> 상권 서비스_업종_코드_명 구성 칸
SVC = {"한식": ["한식음식점"], "분식": ["분식전문점"], "경양식": ["양식음식점"], "일식": ["일식음식점"],
       "중국식": ["중식음식점"], "호프·치킨": ["호프-간이주점", "치킨전문점"], "카페": ["커피-음료"]}
# 현행 행정동 코드 -> 상권 CSV 행정동 코드(개편 전). 키가 상권에 없을 때만 적용.
OLD = {"11740525": "11740520", "11740526": "11740520", "11680675": "11680740",
       "11230515": "11230536", "11230533": "11230536"}


def load_current_dongs(geojson_path) -> dict:
    """현행 서울 행정동 {코드8: 행정동명}. adm_cd2[:8], 이름은 adm_nm 마지막 토큰."""
    gj = json.load(open(Path(geojson_path), encoding="utf-8"))
    return {str(f["properties"]["adm_cd2"])[:8]: f["properties"]["adm_nm"].split()[-1]
            for f in gj["features"] if str(f["properties"]["adm_cd2"]).startswith("11")}


def aggregate_cell(t_idx: dict, s_idx: dict, area_code, comps: list):
    """한 지역(행정동·상권) x 서비스 업종 칸의 점포당 월평균 추정 매출과 최소 점포 수.
    t_idx/s_idx: {(지역코드, 구성 업종명, 분기): 점포 수/매출}. 4분기 평균, 구성 칸마다 분기 최소 MIN_STORES곳,
    결측·하한 미만이면 값 None. 반환 (값 또는 None, min_stores)."""
    sum_s = sum_n = 0.0
    per_min, complete = [], True
    for comp in comps:
        ns = [t_idx.get((area_code, comp, q)) for q in QUARTERS]
        ss = [s_idx.get((area_code, comp, q)) for q in QUARTERS]
        if any(v is None or pd.isna(v) for v in ns):
            per_min.append(0)
            complete = False
            continue
        per_min.append(int(min(ns)))
        sum_n += float(sum(ns))
        if any(v is None or pd.isna(v) for v in ss):
            complete = False
        else:
            sum_s += float(sum(ss))
    min_n = min(per_min)
    ok = complete and min_n >= MIN_STORES and sum_n > 0
    val = sum_s / sum_n / MONTHS_PER_QUARTER if ok else None
    if val is not None and val < MIN_MONTHLY_SALES:
        val = None  # 카드 표본이 점포 수에 비해 적은 칸(source_checks.md)
    return val, min_n


def build_sales(sales: pd.DataFrame, stores: pd.DataFrame, dongs: dict, built_at: str = None):
    """sales: 기준_년분기_코드, 행정동_코드, 서비스_업종_코드_명, 당월_매출_금액.
    stores: 기준_년분기_코드, 행정동_코드, 서비스_업종_코드_명, 전체_점포_수.
    반환: (DataFrame[2.5 스키마], 매핑 실패 코드 목록)."""
    built_at = built_at or datetime.now().astimezone().isoformat(timespec="seconds")
    s = sales[sales["기준_년분기_코드"].isin(QUARTERS)].copy()
    t = stores[stores["기준_년분기_코드"].isin(QUARTERS)].copy()
    for df in (s, t):
        df["행정동_코드"] = df["행정동_코드"].astype(str)
    key = ["행정동_코드", "서비스_업종_코드_명", "기준_년분기_코드"]
    s_idx = s.drop_duplicates(key).set_index(key)["당월_매출_금액"].to_dict()
    t_idx = t.drop_duplicates(key).set_index(key)["전체_점포_수"].to_dict()
    known = set(t["행정동_코드"])
    rows, failed = [], []
    for code, name in dongs.items():
        src = code if code in known else OLD.get(code)
        if src is None or src not in known:
            failed.append(code)
            continue  # 매핑 실패 동은 저장하지 않음(core가 표에 없는 코드로 구분)
        for ind, comps in SVC.items():
            val, min_n = aggregate_cell(t_idx, s_idx, src, comps)
            rows.append({"dong_code": code, "dong_name": name, "industry": ind,
                         "monthly_sales_per_store": val, "min_stores": int(min_n),
                         "period": PERIOD, "built_at": built_at})
    out = pd.DataFrame(rows)
    out["monthly_sales_per_store"] = out["monthly_sales_per_store"].astype(float)
    return out, failed
