"""호실 판정 검수 워크시트(30건)와 데모용 카페 후보 선별. 상호는 쓰지 않는다.

실행: python -m analysis.spot_check           (워크시트 data/processed/spot_check_30.csv, 카페 후보 요약 출력)
core.history.judge를 그대로 호출해 서비스와 같은 판정을 얻는다(읽기만).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .build import INDUSTRY
from .clean import CUTOFF, clean
from .keys import add_keys
from .load import load_raw

# 대형 시설·아파트 상가·역사 등 서울시 점포이력에 없을 가능성이 높은 주소 표기
EXCLUDE_ADDR = re.compile(r"아파트|APT|apt|역사|[가-힣]역[ ,)]|지하철|백화점|마트|몰[ ,)]|타워|센터|단지|호텔|시장|터미널|"
                          r"상가동|세상|자이|푸르지오|래미안|힐스테이트|캐슬|아이파크|더샵|빌리지|파크|스퀘어|프라자|플라자|컨벤션|전시|병원|대학|학교")
MAX_BUILDING = 30        # 같은 도로명 키 기록 수 상한
MIN_OLD_YEAR = 2018      # 건물에 이 연도 이전 개업 기록이 있어야 함(신축 제외)
LEVELS = ("spot", "floor", "building")


def load_frame(root: Path) -> pd.DataFrame:
    """정제본 + spots 컬럼을 같은 행 순서로 붙인 표(주소 원문 포함, 출력 금지)."""
    d = add_keys(clean(load_raw(root / "data/raw"), CUTOFF))
    s = pd.read_parquet(root / "data/processed/spots.parquet")
    assert len(d) == len(s) and (d["road_key"].fillna("") == s["road_key"].fillna("")).all()
    out = s.copy()
    out["도로명주소"] = d["도로명주소"].values
    out["gu"] = d["gu"].values
    return out


def eligible(f: pd.DataFrame) -> pd.DataFrame:
    """영업 중·운영자 연결·단일 층·면적 있음·일반 상가로 보이는 업소."""
    n_b = f.groupby("road_key")["road_key"].transform("size")
    year = pd.to_datetime(f["open_date"]).dt.year
    first = year.groupby(f["road_key"]).transform("min").fillna(9999)
    ok = (f["is_open"] & f["op_info"].eq("matched") & f["area"].gt(0) & f["floors"].map(len).eq(1)
          & f["road_key"].notna() & f["gu"].ne("?") & n_b.le(MAX_BUILDING) & first.lt(MIN_OLD_YEAR)
          & ~f["도로명주소"].fillna("").str.contains(EXCLUDE_ADDR))
    return f[ok]


def run_judge(by_key: dict, row, floor: int, area: float):
    from core.history import judge
    sub = by_key[row["road_key"]]
    return judge(sub, row["road_key"], row["jibun_key"] or "", floor, area, 36.0)


def build_worksheet(f: pd.DataFrame, per_level: int = 10, seed: int = 20261223, per_gu: int = 2) -> pd.DataFrame:
    cand = eligible(f).sample(frac=1, random_state=seed)
    by_key = {k: g for k, g in f[f["road_key"].isin(cand["road_key"])].groupby("road_key")}
    # 질의: spot = 자기 층·면적, floor = 같은 층·면적 2.5배(면적 불일치), building = 기록 없는 층(40)
    queries = {"spot": lambda r: (r["floors"][0], r["area"]),
               "floor": lambda r: (r["floors"][0], round(r["area"] * 2.5, 1)),
               "building": lambda r: (40, r["area"])}
    picked = {lv: [] for lv in LEVELS}
    used_keys, gu_cnt = set(), {lv: {} for lv in LEVELS}
    for _, r in cand.iterrows():
        if all(len(v) >= per_level for v in picked.values()):
            break
        if r["road_key"] in used_keys:
            continue
        for lv in LEVELS:
            if len(picked[lv]) >= per_level or gu_cnt[lv].get(r["gu"], 0) >= per_gu:
                continue
            fl, ar = queries[lv](r)
            h = run_judge(by_key, r, int(fl), float(ar))
            if h.level != lv or h.n_closed < 1:
                continue
            picked[lv].append({"자치구": r["gu"], "도로명주소": r["도로명주소"], "층": int(fl), "면적": float(ar),
                               "우리 판정 단위": lv, "폐업 수": h.n_closed,
                               "운영자 교체 수": h.n_operator_changes if h.n_operator_changes is not None else ""})
            gu_cnt[lv][r["gu"]] = gu_cnt[lv].get(r["gu"], 0) + 1
            used_keys.add(r["road_key"])
            break
    rows = [x for lv in LEVELS for x in picked[lv]]
    ws = pd.DataFrame(rows)
    ws.insert(0, "번호", range(1, len(ws) + 1))
    for c in ("서울시_점포수", "서울시_운영자수", "일치여부", "메모"):
        ws[c] = ""
    return ws


def cafe_candidates(f: pd.DataFrame, k: int = 5, seed: int = 20261223) -> pd.DataFrame:
    e = eligible(f)
    e = e[e["area"].le(150) & (e["industry"] == "카페") & e["floors"].map(lambda x: list(x) == [1])]
    by_key = {key: g for key, g in f[f["road_key"].isin(e["road_key"])].groupby("road_key")}
    rows, seen = [], set()
    for _, r in e.sample(frac=1, random_state=seed).iterrows():
        if r["road_key"] in seen:
            continue
        h = run_judge(by_key, r, 1, float(r["area"]))
        if h.level != "spot":
            continue
        ch = h.n_operator_changes or 0
        if h.n_closed >= 2 or ch >= 3:
            seen.add(r["road_key"])
            rows.append({"자치구": r["gu"], "도로명주소": r["도로명주소"], "층": 1, "면적": float(r["area"]),
                         "판정 단위": h.level, "폐업 수": h.n_closed, "교체 수": ch})
            if len(rows) >= k:
                break
    return pd.DataFrame(rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    f = load_frame(root)
    print(f"검수 후보 풀 {len(eligible(f)):,}건 (전체 {len(f):,})")
    ws = build_worksheet(f)
    out = root / "data/processed/spot_check_30.csv"
    ws.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"워크시트 {len(ws)}건 -> {out.name}, 판정 단위별 {ws['우리 판정 단위'].value_counts().to_dict()}, "
          f"자치구 {ws['자치구'].nunique()}곳")
    c = cafe_candidates(f)
    print("카페 후보")
    print(c.to_string(index=False))


if __name__ == "__main__":
    main()
