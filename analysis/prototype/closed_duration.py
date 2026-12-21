"""폐업 업소만의 업종별 평균 영업 기간 (확인 질문 규칙 2의 서울 기준값)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(sys.argv[1])
cols = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소"]
df = pd.concat([pd.read_csv(ROOT / "data/raw" / f, encoding="cp949", usecols=cols, low_memory=False)
                for f in ["식품_일반음식점_서울특별시.csv", "식품_휴게음식점_서울특별시.csv"]], ignore_index=True)
CUT = pd.Timestamp("2026-12-16")
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
G = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
     "호프/통닭": "호프·치킨", "통닭(치킨)": "호프·치킨", "커피숍": "카페", "까페": "카페"}
# 본 파이프라인과 같은 순서: 대상 업종·2015년 이후 개업 전체에서 30일 미만 제거 후, 지번당 50건 이상(대형 시설) 제거
d = df[df["업태구분명"].isin(G) & df["open"].notna() & (df["open"] >= "2015-01-01")].copy()
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUT))
d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip()
d = d[d.groupby("addr")["addr"].transform("size") < 50]
d = d[d["open"] <= "2024-12-16"]
d = d[d["closed"]]
d["g"] = d["업태구분명"].map(G)
r = d.groupby("g")["days"].agg(n="size", mean_m=lambda x: x.mean() / 30.44, median_m=lambda x: x.median() / 30.44)
print(r.round(1).to_string())
print(f"전체 폐업 {len(d):,}곳 평균 {d.days.mean()/30.44:.1f}개월")
