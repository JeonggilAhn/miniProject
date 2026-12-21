import sys, numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
cols = ["인허가일자","폐업일자","영업상태명","업태구분명","지번주소","도로명주소","사업장명","소재지면적"]
df = pd.concat([pd.read_csv(f"data/raw/{f}", encoding="cp949", usecols=cols, low_memory=False) for f in ["식품_일반음식점_서울특별시.csv","식품_휴게음식점_서울특별시.csv"]], ignore_index=True)
CUT = pd.Timestamp("2026-12-16")
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce"); df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
T = {"한식","분식","경양식","일식","중국식","호프/통닭","통닭(치킨)","커피숍","까페"}
d = df[df["open"].between("2015-01-01", CUT) & df["업태구분명"].isin(T)].copy()
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUT)); d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip(); d = d[d.groupby("addr")["addr"].transform("size") < 50]
ALL = d.copy()
def km_median(days, ev):
    t, e = np.asarray(days), np.asarray(ev, bool); s = 1.0
    for ut in np.unique(t[e]):
        s *= 1 - ((t == ut) & e).sum() / (t >= ut).sum()
        if s <= 0.5: return ut
    return None
print(f"[#3] 전체 KM 중앙 {km_median(ALL.days, ALL.closed)/365:.2f}년 | 전체 폐업 업소 평균 영업 {ALL[ALL.closed].days.mean()/30.44:.1f}개월")
d = d[d["도로명주소"].astype(str).str.contains("층")].copy()
d["spot"] = d["도로명주소"].astype(str).str.replace(r"\s+"," ",regex=True).str.strip()
d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce"); d = d[d["area"] > 0]
def maxc(g):
    ev = sorted([(o,1) for o in g["open"]] + [(e,-1) for e in g["end"]], key=lambda x:(x[0],x[1])); c=m=0
    for _,v in ev: c+=v; m=max(m,c)
    return m
mem = []; info = []
for spot, g in d.groupby("spot"):
    if len(g) < 3: continue
    med = g["area"].median(); g2 = g[(g["area"]-med).abs() <= med*0.15]
    if len(g2) < 3 or maxc(g2) > 1: continue
    info.append((spot, int(g2.closed.sum()), len(g2)))
    if g2.closed.sum() >= 3: mem.append(g2)
M = pd.concat(mem); I = pd.DataFrame(info, columns=["spot","closed","n"])
print(f"[#3] 3번↑ 폐업 자리 {I[I.closed>=3].shape[0]}곳, 소속 업소 {len(M):,} | KM 중앙 {km_median(M.days, M.closed)/30.44:.1f}개월 | 폐업 업소 평균 {M[M.closed].days.mean()/30.44:.1f}개월")
print(f"[#5] 폐업 횟수 분포(순차 자리): {I.closed.value_counts().sort_index().to_dict()} | 6회↑ {int((I.closed>=6).sum())}곳")
# #6 면적 통제
cols2 = ["인허가일자","폐업일자"]
X = df[df["업태구분명"].isin(T) & df["open"].notna()].copy()
X = X[~(X["closed"] & X["close"].isna())]
X["end"] = pd.to_datetime(np.where(X["closed"], X["close"], CUT)); X["days"] = (X["end"] - X["open"]).dt.days
X = X[X["days"] >= 30]; X["addr"] = X["지번주소"].astype(str).str.strip(); X = X[X.groupby("addr")["addr"].transform("size") < 50]
X["area"] = pd.to_numeric(X["소재지면적"], errors="coerce")
X["floor_txt"] = X["도로명주소"].astype(str).str.extract(r"(지하\s?\d+층|\d+층)")[0]
X["spot"] = np.where(X["floor_txt"].notna(), X["도로명주소"].astype(str).str.replace(r"\s+"," ",regex=True).str.strip(), None)
X = X.sort_values("open").reset_index(drop=True); pn = np.zeros(len(X))
for _, idx in X[X["spot"].notna()].groupby("spot").groups.items():
    if len(idx) < 2: continue
    g = X.loc[idx]; o,c,a,cl = g["open"].values, g["close"].values, g["area"].values, g["closed"].values
    for i, ri in enumerate(idx):
        pn[ri] = (cl & (c < o[i]) & (np.abs(a - a[i]) <= 0.15*np.nan_to_num(a[i], nan=0) + 1e-9)).sum()
X["prior"] = pn
s = X[X["open"].between("2015-01-01", CUT - pd.DateOffset(years=2))].copy()
s["y"] = (s["closed"] & (s["days"] <= 730)).astype(int)
print(f"[#6] 표본 {len(s):,} | 이력 있음 {(s.prior>0).sum():,} ({s[s.prior>0].y.mean():.1%}) / 없음 {(s.prior==0).sum():,} ({s[s.prior==0].y.mean():.1%}) / 3회↑ {(s.prior>=3).sum():,} ({s[s.prior>=3].y.mean():.1%})")
print(f"     면적 중앙값: 이력 있음 {s[s.prior>0].area.median():.1f} / 없음 {s[s.prior==0].area.median():.1f}")
s["bin"] = pd.cut(s["area"], [0,20,33,50,100,1e9], labels=["~20","20~33","33~50","50~100","100~"])
tb = s.groupby(["bin", s.prior>0], observed=True)["y"].agg(["mean","size"]).unstack()
print("     면적 구간별 폐업률(이력 없음/있음):"); print(tb.round(3).to_string())
s["ub"] = s["업태구분명"]
w = s.groupby(["bin","ub", s.prior>0], observed=True)["y"].mean().unstack()
cnt = s[s.prior>0].groupby(["bin","ub"], observed=True).size()
w = w.dropna(); diff = (w[True]-w[False]); wt = cnt.reindex(diff.index).fillna(0)
print(f"     면적×업종 통제 가중 평균 차이: {(diff*wt).sum()/wt.sum()*100:.1f}%p")
# #13 양도 추정
def nm(x): return str(x).replace(" ","").lower()
X["nm"] = X["사업장명"].map(nm)
cl = X[X.closed & X.spot.notna()]; nx = X[X.spot.notna()]
mg = cl[["spot","nm","close"]].merge(nx[["spot","nm","open"]], on="spot", suffixes=("","_n"))
mg = mg[(mg.open >= mg.close - pd.Timedelta(days=7)) & (mg.open <= mg.close + pd.Timedelta(days=30))]
same = mg[mg.nm == mg.nm_n].drop_duplicates(["spot","close"]); anyn = mg.drop_duplicates(["spot","close"])
print(f"[#13] 층 정보 있는 폐업 {len(cl):,}건 중 30일 내 같은 자리 재개업 {len(anyn):,} ({len(anyn)/len(cl):.1%}), 그중 같은 상호 {len(same):,} ({len(same)/len(cl):.1%})")
