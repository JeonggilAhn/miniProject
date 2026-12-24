"""3.7 sales panel: 5 dong + 5 trdar cells recomputed from raw Seoul CSVs vs built parquet. Usage: PYTHONPATH=. python analysis/measure/sales_check.py"""
import pandas as pd
Q = [20253, 20254, 20261, 20262]
SVC = {"한식": "한식음식점", "분식": "분식전문점", "일식": "일식음식점", "중국식": "중식음식점", "카페": "커피-음료"}
def rd(name):
    for enc in ("utf-8-sig", "cp949"):
        try: return pd.read_csv(f"data/raw/seoul/서울시 상권분석서비스({name}).csv", encoding=enc, low_memory=False)
        except UnicodeDecodeError: pass
def indep(sales, stores, key, code, comp):
    s = sales[(sales[key] == code) & (sales["서비스_업종_코드_명"] == comp) & sales["기준_년분기_코드"].isin(Q)].drop_duplicates("기준_년분기_코드")
    t = stores[(stores[key] == code) & (stores["서비스_업종_코드_명"] == comp) & stores["기준_년분기_코드"].isin(Q)].drop_duplicates("기준_년분기_코드")
    if len(s) < 4 or len(t) < 4: return None, None
    return s["당월_매출_금액"].sum() / t["전체_점포_수"].sum() / 3, int(t["전체_점포_수"].min())
for unit, key, built, codecol in (("행정동", "행정동_코드", "sales_dong", "dong_code"), ("상권", "상권_코드", "sales_trdar", "trdar_cd")):
    sales, stores = rd(f"추정매출-{unit}"), rd(f"점포-{unit}")
    b = pd.read_parquet(f"data/processed/{built}.parquet")
    b = b[b.monthly_sales_per_store.notna() & b.industry.isin(SVC)]
    b = b[b[codecol].astype(str).isin(set(sales[key].astype(str)))].sample(5, random_state=24)
    sales[key] = sales[key].astype(str); stores[key] = stores[key].astype(str)
    for _, r in b.iterrows():
        v, mn = indep(sales, stores, key, str(r[codecol]), SVC[r.industry])
        ok = v is not None and abs(v - r.monthly_sales_per_store) / v < 1e-6 and mn == r.min_stores
        print(unit, r.industry, f"built {r.monthly_sales_per_store/1e4:,.0f}만 indep {v/1e4 if v else float('nan'):,.0f}만 min {r.min_stores}/{mn}", "OK" if ok else "DIFF")
