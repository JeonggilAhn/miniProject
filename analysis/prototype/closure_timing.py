"""같은 조건 칸에서 개업 후 몇 개월째에 폐업이 몰리는지 (3년 추적 가능한 개업분, 6개월 구간)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(sys.argv[1])
cols = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소", "도로명주소", "소재지면적"]
df = pd.concat([pd.read_csv(ROOT / "data/raw" / f, encoding="cp949", usecols=cols, low_memory=False)
                for f in ["식품_일반음식점_서울특별시.csv", "식품_휴게음식점_서울특별시.csv"]], ignore_index=True)
CUT = pd.Timestamp("2026-12-16")
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
T = {"한식", "분식", "경양식", "일식", "중국식", "호프/통닭", "통닭(치킨)", "커피숍", "까페"}
d = df[df["업태구분명"].isin(T) & df["open"].notna() & (df["open"] >= "2015-01-01")].copy()
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUT))
d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip()
d = d[d.groupby("addr")["addr"].transform("size") < 50]
d = d[d["open"] <= "2024-12-16"]
d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce")
ft = d["도로명주소"].astype(str).str.extract(r"(지하\s?\d+층|\d+층)")[0]
d["under"] = ft.str.startswith("지하").astype("boolean").fillna(False).astype(bool)
d["floor_known"] = ft.notna()
d["g"] = d["업태구분명"].replace({"호프/통닭": "호프·치킨", "통닭(치킨)": "호프·치킨", "커피숍": "카페", "까페": "카페"})
d["abin"] = pd.cut(d["area"], [0, 20, 33, 50, 100, np.inf], labels=["<20", "20~33", "33~50", "50~100", "100+"])
d["m"] = d["days"] / 30.44


def km_interval(g, edges=(1, 6, 12, 18, 24, 30, 36)):
    """KM(중도절단 포함)으로 구간별 폐업 확률 = S(시작) - S(끝), 개업 대비 %."""
    t, e = g["m"].values, g["closed"].values.astype(bool)
    times = np.sort(np.unique(t[e]))
    S, surv = 1.0, {}
    for u in times:
        n = (t >= u).sum(); k = ((t == u) & e).sum()
        S *= 1 - k / n; surv[u] = S
    def S_at(x):
        ks = [u for u in times if u <= x]
        return surv[ks[-1]] if ks else 1.0
    out = [(f"{a}~{b}", (S_at(a) - S_at(b)) * 100) for a, b in zip(edges[:-1], edges[1:])]
    return out, (t >= 36).sum()


c = d[(d.g == "호프·치킨") & (d.abin == "20~33") & d.floor_known & ~d.under]
iv, risk36 = km_interval(c)
print(f"호프·치킨 20~33㎡ 지상, 2015~2024 개업 {len(c):,}곳 (36개월 시점 추적 중 {risk36:,}곳)")
for k, v in iv: print(f"  {k}개월: {v:.1f}%")
first2 = sum(v for k, v in iv[:4]); total3 = sum(v for k, v in iv)
print(f"  3년 안 폐업(KM) {total3:.1f}%, 그중 첫 24개월 {first2:.1f}%p ({first2/total3:.0%})")

# 70칸 표본: 36개월 시점 추적 중 업소 수
cells = d[d.floor_known].groupby(["g", "abin", "under"], observed=True)
r36 = cells["m"].apply(lambda x: (x >= 36).sum())
print(f"칸 수 {len(r36)}, 36개월 추적 중 100곳 미만 칸 {(r36 < 100).sum()}개, 30곳 미만 {(r36 < 30).sum()}개")
