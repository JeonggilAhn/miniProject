import sys
import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
cols = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소", "도로명주소"]
df = pd.concat([pd.read_csv(p, encoding="cp949", usecols=cols, low_memory=False) for p in sys.argv[1:]],
               ignore_index=True)
CUTOFF = pd.Timestamp("2026-12-16")  # 데이터 최신 일자
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
raw_n = len(df)

# 분석 대상: 2015년 이후 개업, 대표 창업 업종
TARGET = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
          "호프/통닭": "호프·치킨", "통닭(치킨)": "호프·치킨", "커피숍": "카페", "까페": "카페"}
d = df[df["open"].between("2015-01-01", CUTOFF) & df["업태구분명"].isin(TARGET)].copy()
d["업종"] = d["업태구분명"].map(TARGET)
n_before = len(d)
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = np.where(d["closed"], d["close"], CUTOFF)
d["days"] = (pd.to_datetime(d["end"]) - d["open"]).dt.days
d = d[d["days"] >= 0]
# 행사용 단기 인허가 제거: 30일 이내 폐업
short = d["closed"] & (d["days"] < 30)
# 대형 시설 제거: 같은 지번에 2015년 이후 인허가 50건 이상
d["addr"] = d["지번주소"].astype(str).str.strip()
big = d.groupby("addr")["addr"].transform("size") >= 50
print(f"원본 {raw_n:,}건 → 2015년 이후·대상 업종 {n_before:,}건")
print(f"  제거: 30일 내 폐업 {short.sum():,}건, 대형 시설(지번당 50건↑) {(big & ~short).sum():,}건")
d = d[~short & ~big]
print(f"  분석 대상 {len(d):,}건 (폐업 {d['closed'].sum():,} / 영업 중 {(~d['closed']).sum():,})")


def km(days, event, at):
    order = np.argsort(days)
    t, e = np.asarray(days)[order], np.asarray(event)[order]
    s, n, res, i = 1.0, len(t), {}, 0
    times = np.unique(t[e])
    for ut in times:
        while i < len(t) and t[i] < ut:
            i += 1
        at_risk = len(t) - i
        deaths = ((t == ut) & e).sum()
        for a in at:
            if a not in res and ut > a:
                res[a] = s
        s *= 1 - deaths / at_risk
    for a in at:
        res.setdefault(a, s)
    median = next((ut for ut in times if False), None)
    return res


def km_full(days, event):
    t, e = np.asarray(days), np.asarray(event, dtype=bool)
    times = np.unique(t[e])
    s, curve = 1.0, []
    for ut in times:
        at_risk = (t >= ut).sum()
        deaths = ((t == ut) & e).sum()
        s *= 1 - deaths / at_risk
        curve.append((ut, s))
    return curve


def surv_at(curve, day):
    s = 1.0
    for ut, v in curve:
        if ut > day:
            break
        s = v
    return s


def median_of(curve):
    return next((ut for ut, v in curve if v <= 0.5), None)


print("\n== Kaplan-Meier 생존율 (2015년 이후 개업, 영업 중 업소 포함)")
print(f"{'업종':<8}{'표본':>9}{'1년':>8}{'3년':>8}{'5년':>8}{'중앙 생존(년)':>14}")
for name in ["전체", "카페", "호프·치킨", "분식", "한식", "경양식", "일식", "중국식"]:
    g = d if name == "전체" else d[d["업종"] == name]
    c = km_full(g["days"].values, g["closed"].values)
    med = median_of(c)
    print(f"{name:<8}{len(g):>9,}{surv_at(c,365):>8.1%}{surv_at(c,365*3):>8.1%}{surv_at(c,365*5):>8.1%}"
          f"{(med/365 if med else float('nan')):>14.1f}")

print("\n== 같은 자리 교체 (도로명주소에 층 정보가 있는 업소만, 2015년 이후 대상 업종)")
r = d[d["도로명주소"].astype(str).str.contains("층")].copy()
r["spot"] = r["도로명주소"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
cnt = r.groupby("spot").size()
print(f"  층 정보 있는 업소 {len(r):,}건, 고유 자리 {len(cnt):,}곳")
for k in (3, 5):
    print(f"  {k}번 이상 업소가 바뀐 자리: {(cnt >= k).sum():,}곳 ({(cnt >= k).mean():.1%})")
closed_spot = r[r["closed"]].groupby("spot").size()
print(f"  같은 자리에서 3번 이상 폐업: {(closed_spot >= 3).sum():,}곳")
