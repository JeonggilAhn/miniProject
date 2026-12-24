"""현행 서울 행정동 -> 매출 표(sales_dong.parquet) 매핑 점검. 실행: python -m analysis.measure.dong_mapping [프로젝트 루트]
결과: data/processed/dong_mapping.json (동 이름만, 상호·주소 없음)"""
import json
import sys
from pathlib import Path

import pandas as pd

from analysis.sales import OLD, load_current_dongs


def main(root="."):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root)
    dongs = load_current_dongs(root / "data/raw/geo/HangJeongDong_ver20261001.geojson")
    sd = pd.read_parquet(root / "data/processed/sales_dong.parquet")
    mapped = set(sd["dong_code"].astype(str))
    seoul = root / "data/raw/seoul"
    stores = pd.read_csv(seoul / "서울시 상권분석서비스(점포-행정동).csv", encoding="utf-8-sig", usecols=["행정동_코드"])
    known = set(stores["행정동_코드"].astype(str))
    direct = [c for c in dongs if c in known]
    remap = {c: OLD[c] for c in dongs if c not in known and c in OLD and OLD[c] in known}
    unmapped = {c: n for c, n in dongs.items() if c not in mapped}
    # 매출 값이 하나라도 있는 동
    has_val = set(sd[sd["monthly_sales_per_store"].notna()]["dong_code"].astype(str))
    res = {"n_total": len(dongs), "n_mapped": len(mapped), "n_direct": len(direct), "n_remapped": len(remap),
           "remapped": {c: {"name": dongs[c], "source": s} for c, s in remap.items()},
           "unmapped": [{"code": c, "name": n} for c, n in sorted(unmapped.items())],
           "n_with_any_sales_value": len(has_val),
           "built_at": str(sd["built_at"].iloc[0]) if "built_at" in sd else None}
    (root / "data/processed/dong_mapping.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"현행 서울 행정동 {res['n_total']} | 매핑 {res['n_mapped']} (직접 {res['n_direct']}, 개편 매핑 {res['n_remapped']}) | 실패 {len(unmapped)} | 매출 값 1개 이상 있는 동 {res['n_with_any_sales_value']}")
    for u in res["unmapped"]:
        print("  미매핑", u["code"], u["name"])
    for c, v in res["remapped"].items():
        print("  개편 매핑", c, v["name"], "<-", v["source"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
