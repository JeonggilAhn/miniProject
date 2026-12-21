import sys, re
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
cols = ["인허가일자","폐업일자","영업상태명","업태구분명","지번주소","도로명주소","사업장명","소재지면적"]
df = pd.concat([pd.read_csv(p, encoding="cp949", usecols=cols, low_memory=False) for p in sys.argv[1:]], ignore_index=True)
CUTOFF = pd.Timestamp("2026-12-16")
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce"); df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
TARGET = {"한식","분식","경양식","일식","중국식","호프/통닭","통닭(치킨)","커피숍","까페"}
d = df[df["open"].between("2015-01-01", CUTOFF) & df["업태구분명"].isin(TARGET)].copy()
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUTOFF))
d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip()
d = d[d.groupby("addr")["addr"].transform("size") < 50]
d = d[d["도로명주소"].astype(str).str.contains("층")]
d["spot"] = d["도로명주소"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()

def max_concurrent(g):
    ev = sorted([(o, 1) for o in g["open"]] + [(e, -1) for e in g["end"]], key=lambda x: (x[0], x[1]))
    c = m = 0
    for _, v in ev:
        c += v; m = max(m, c)
    return m

# 1) 혜화동 사례 상세 (상호는 출력하지 않음)
s = d[d["spot"].str.contains("혜화동") ]
cand = s.groupby("spot").filter(lambda g: len(g) >= 10)
for spot, g in cand.groupby("spot"):
    print("혜화동 사례 | 최대 동시 영업:", max_concurrent(g), "| 면적:", sorted(g["소재지면적"].round(0).unique().tolist()))
    for _, r in g.sort_values("open").iterrows():
        print(f"   {r['open'].date()} ~ {r['end'].date()} ({r['days']}일) {r['업태구분명']}")

# 2) 전체: 3번 이상 폐업한 자리 중 '순차 교체'(동시 영업 최대 1곳)인 비율
closed_cnt = d[d["closed"]].groupby("spot").size()
spots = closed_cnt[closed_cnt >= 3].index
sub = d[d["spot"].isin(spots)]
mc = sub.groupby("spot").apply(max_concurrent)
print(f"\n3번 이상 폐업한 자리 {len(mc):,}곳 중 동시 영업이 1곳뿐인 자리(순차 교체): {(mc == 1).sum():,}곳 ({(mc == 1).mean():.1%})")
print(f"동시 영업 2곳 이하: {(mc <= 2).sum():,}곳")

print("\n== 강화된 '같은 자리' 정의: 도로명주소+층 + 면적 ±15% + 영업 기간 비중첩(순차)")
d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce")
d = d[d["area"] > 0]
rows = []
for spot, g in d.groupby("spot"):
    if len(g) < 3:
        continue
    med = g["area"].median()
    g2 = g[(g["area"] - med).abs() <= med * 0.15].sort_values("open")
    if len(g2) < 3 or max_concurrent(g2) > 1:
        continue
    rows.append((spot, len(g2), int(g2["closed"].sum()), g2["days"].mean() / 30.44,
                 (g2["업태구분명"].isin({"커피숍","까페"})).mean(), med, g2))
res = pd.DataFrame([r[:6] for r in rows], columns=["spot","n","closed","mean_m","cafe","area"])
for k in (3, 4, 5):
    print(f"  {k}번 이상 폐업한 자리: {(res.closed >= k).sum():,}곳")
print(f"  그 자리들의 평균 영업 기간(3번↑): {res[res.closed>=3].mean_m.mean():.1f}개월")
print("\n== 사례 후보 (순차, 면적 일정, 폐업 4번 이상) - 구·동만 표시")
top = sorted([r for r in rows if r[2] >= 4], key=lambda r: (-r[2], r[3]))[:6]
for spot, n, c, m, cafe, area, g2 in top:
    gu = re.match(r"서울특별시 (\S+구)", spot); dong = re.search(r"\((\S+?동)", spot)
    floor = re.search(r"(지하\s?\d+층|\d+층)", spot)
    kinds = "→".join(g2["업태구분명"].tolist())
    print(f"- {gu.group(1) if gu else '?'} {dong.group(1) if dong else ''} {floor.group(1) if floor else ''} 약 {area:.0f}㎡ | 업소 {n}, 폐업 {c}, 평균 {m:.1f}개월")
    print(f"    {g2['open'].min().date()}~ | {kinds}")
