import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import STRtree, points
from shapely.geometry import shape
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(sys.argv[1])
RAW, SEOUL = ROOT / "data/raw", ROOT / "data/raw/seoul"
CUTOFF = pd.Timestamp("2026-12-16")

# ---------- 1. 인허가 로드·정제 ----------
cols = ["인허가일자", "폐업일자", "영업상태명", "업태구분명", "지번주소", "도로명주소", "소재지면적", "좌표정보(X)", "좌표정보(Y)", "사업장명"]
df = pd.concat([pd.read_csv(RAW / f, encoding="cp949", usecols=cols, low_memory=False)
                for f in ["식품_일반음식점_서울특별시.csv", "식품_휴게음식점_서울특별시.csv"]], ignore_index=True)
OURS = {"한식": "한식", "분식": "분식", "경양식": "경양식", "일식": "일식", "중국식": "중국식",
        "호프/통닭": "호프치킨", "통닭(치킨)": "호프치킨", "커피숍": "카페", "까페": "카페"}
SVC = {"한식": "한식음식점", "분식": "분식전문점", "경양식": "양식음식점", "일식": "일식음식점", "중국식": "중식음식점",
       "호프/통닭": "호프-간이주점", "통닭(치킨)": "치킨전문점", "커피숍": "커피-음료", "까페": "커피-음료"}
df["open"] = pd.to_datetime(df["인허가일자"], errors="coerce")
df["close"] = pd.to_datetime(df["폐업일자"], errors="coerce")
df["closed"] = df["영업상태명"].eq("폐업")
d = df[df["업태구분명"].isin(OURS) & df["open"].notna()].copy()
d["업종"] = d["업태구분명"].map(OURS)
d["svc"] = d["업태구분명"].map(SVC)
d = d[~(d["closed"] & d["close"].isna())]
d["end"] = pd.to_datetime(np.where(d["closed"], d["close"], CUTOFF))
d["days"] = (d["end"] - d["open"]).dt.days
d = d[d["days"] >= 30]
d["addr"] = d["지번주소"].astype(str).str.strip()
d = d[d.groupby("addr")["addr"].transform("size") < 50]
d["area"] = pd.to_numeric(d["소재지면적"], errors="coerce")
d["gu"] = d["지번주소"].astype(str).str.extract(r"서울특별시 (\S+구)")[0].fillna("?")
d["floor_txt"] = d["도로명주소"].astype(str).str.extract(r"(지하\s?\d+층|\d+층)")[0]
d["floor"] = d["floor_txt"].str.extract(r"(\d+)")[0].astype(float) * np.where(d["floor_txt"].str.contains("지하", na=False), -1, 1)
d["spot"] = np.where(d["floor_txt"].notna(),
                     d["도로명주소"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip(), None)

# ---------- 2. 같은 자리 과거 이력 ----------
d = d.sort_values("open").reset_index(drop=True)
prior_n = np.zeros(len(d)); prior_mean = np.full(len(d), np.nan)
for _, idx in d[d["spot"].notna()].groupby("spot").groups.items():
    if len(idx) < 2:
        continue
    g = d.loc[idx]
    o, c, a, dd, cl = g["open"].values, g["close"].values, g["area"].values, g["days"].values, g["closed"].values
    for i, ri in enumerate(idx):
        m = cl & (c < o[i]) & (np.abs(a - a[i]) <= 0.15 * np.nan_to_num(a[i], nan=0) + 1e-9)
        if m.any():
            prior_n[ri] = m.sum(); prior_mean[ri] = dd[m].mean()
d["prior_closures"] = prior_n
d["prior_mean_days"] = prior_mean

# ---------- 3. 좌표 → 행정동 (CRS 후보 비교) ----------
gj = json.load(open(RAW / "geo/HangJeongDong_ver20261001.geojson", encoding="utf-8"))
feats = [f for f in gj["features"] if str(f["properties"]["adm_cd2"]).startswith("11")]
polys = [shape(f["geometry"]) for f in feats]
codes = np.array([str(f["properties"]["adm_cd2"])[:8] for f in feats])
gus = np.array([f["properties"]["sggnm"] for f in feats])
OLD = {"11740525": "11740520", "11740526": "11740520", "11680675": "11680740",
       "11230515": "11230536", "11230533": "11230536"}
tree = STRtree(polys)
xy = d[["좌표정보(X)", "좌표정보(Y)"]].apply(pd.to_numeric, errors="coerce")
has_xy = xy.notna().all(axis=1).values


def assign(epsg):
    tr = Transformer.from_crs(epsg, "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(xy["좌표정보(X)"].values[has_xy], xy["좌표정보(Y)"].values[has_xy])
    pt_idx, poly_idx = tree.query(points(lon, lat), predicate="within")
    out = np.full(has_xy.sum(), -1)
    out[pt_idx] = poly_idx
    return out


best = None
sample = np.random.default_rng(0).choice(has_xy.sum(), 20000, replace=False)
gu_xy = d["gu"].values[has_xy]
for epsg in ("EPSG:2097", "EPSG:5174"):
    res = assign(epsg)
    hit = res[sample] >= 0
    match = (gus[res[sample][hit]] == gu_xy[sample][hit]).mean()
    print(f"{epsg}: 서울 경계 안 {hit.mean():.1%}, 자치구 일치 {match:.2%}")
    if best is None or match > best[1]:
        best = (epsg, match, res)
print(f"→ 사용 좌표계 {best[0]}")
dong = np.full(len(d), None, dtype=object)
r = best[2]
dong[np.where(has_xy)[0][r >= 0]] = codes[r[r >= 0]]
d["dong"] = pd.Series(dong).map(lambda c: OLD.get(c, c) if c else None)
print(f"행정동 판정: {d['dong'].notna().mean():.1%} (좌표 없음 {(~has_xy).mean():.1%})")

# ---------- 4. 동네 특성 (개업 직전 분기) ----------
d["q_prev"] = (d["open"] - pd.offsets.QuarterBegin(startingMonth=1)).dt.to_period("Q")
d["q_prev"] = d["open"].dt.to_period("Q") - 1
d["qcode"] = d["q_prev"].dt.year * 10 + d["q_prev"].dt.quarter


def rd(name, enc, usecols):
    t = pd.read_csv(SEOUL / f"서울시 상권분석서비스({name}-행정동).csv", encoding=enc, usecols=usecols)
    t["행정동_코드"] = t["행정동_코드"].astype(str)
    return t


K = ["기준_년분기_코드", "행정동_코드"]
pop = rd("길단위인구", "cp949", K + ["총_유동인구_수"])
res_ = rd("상주인구", "cp949", K + ["총_상주인구_수"])
work = rd("직장인구", "cp949", K + ["총_직장_인구_수"])
chg = rd("상권변화지표", "cp949", K + ["상권_변화_지표_명", "운영_영업_개월_평균", "폐업_영업_개월_평균"])
store = rd("점포", "utf-8-sig", K + ["서비스_업종_코드_명", "전체_점포_수", "프랜차이즈_점포_수", "개업_율", "폐업_률"])
sales = rd("추정매출", "utf-8-sig", K + ["서비스_업종_코드_명", "당월_매출_금액", "당월_매출_건수"])
dongf = pop.merge(res_, on=K, how="outer").merge(work, on=K, how="outer").merge(chg, on=K, how="outer")
svcf = store.merge(sales, on=K + ["서비스_업종_코드_명"], how="left")
svcf["franchise_ratio"] = svcf["프랜차이즈_점포_수"] / svcf["전체_점포_수"].replace(0, np.nan)
svcf["sales_per_store"] = svcf["당월_매출_금액"] / svcf["전체_점포_수"].replace(0, np.nan)
d = d.merge(dongf, left_on=["qcode", "dong"], right_on=K, how="left").drop(columns=K)
d = d.merge(svcf, left_on=["qcode", "dong", "svc"], right_on=K + ["서비스_업종_코드_명"], how="left").drop(columns=K + ["서비스_업종_코드_명"])


# ---------- 5. 지점 단위 특성 (1순위) ----------
from scipy.spatial import cKDTree
t0 = __import__("time").time()
# 전체 업소(모든 업태) - 건물 단위 집계용
allx = df[df["open"].notna()].copy()
allx["end"] = pd.to_datetime(np.where(allx["closed"], allx["close"].fillna(CUTOFF), CUTOFF))
allx["addr"] = allx["지번주소"].astype(str).str.strip()
# 대상 업종 전체(2015 이전 포함) - 경쟁 집계용
U = allx[allx["업태구분명"].isin(OURS)].copy()
U["업종"] = U["업태구분명"].map(OURS)
U[["x", "y"]] = U[["좌표정보(X)", "좌표정보(Y)"]].apply(pd.to_numeric, errors="coerce")
U = U.dropna(subset=["x", "y"]).reset_index(drop=True)
tree_u = cKDTree(U[["x", "y"]].values)
uo, ue, ug = U["open"].values, U["end"].values, U["업종"].values
uc, ucl = U["close"].values, U["closed"].values

target = d[(d["open"] >= "2021-04-01") & (d["open"] <= CUTOFF - pd.DateOffset(years=2)) & d["dong"].notna()].copy()
txy = target[["좌표정보(X)", "좌표정보(Y)"]].apply(pd.to_numeric, errors="coerce").values
nb = tree_u.query_ball_point(txy, r=300)
comp_same = np.zeros(len(target)); comp_all = np.zeros(len(target)); closed_same_1y = np.zeros(len(target))
to, tg = target["open"].values, target["업종"].values
yr = np.timedelta64(365, "D")
for i, js in enumerate(nb):
    js = np.asarray(js)
    if len(js) == 0:
        continue
    active = (uo[js] < to[i]) & (ue[js] > to[i])
    same = ug[js] == tg[i]
    comp_all[i] = active.sum()
    comp_same[i] = (active & same).sum()
    closed_same_1y[i] = (same & ucl[js] & (uc[js] < to[i]) & (uc[js] >= to[i] - yr)).sum()
target["comp_same_300"] = comp_same
target["comp_all_300"] = comp_all
target["closed_same_300_1y"] = closed_same_1y
target["comp_ratio"] = comp_same / np.maximum(comp_all, 1)

# 같은 건물(지번) 동시 영업 업소 수 (모든 음식 업태)
A = allx[["addr", "open", "end", "업태구분명"]]
A = A[A["addr"].isin(set(target["addr"]))]
grp = {k: (g["open"].values, g["end"].values, g["업태구분명"].isin(OURS).values) for k, g in A.groupby("addr")}
bn = np.zeros(len(target))
for i, (a, o) in enumerate(zip(target["addr"].values, to)):
    go, ge, _ = grp[a]
    bn[i] = ((go < o) & (ge > o)).sum()
target["bldg_active"] = bn

# 도로 위계
road = target["도로명주소"].astype(str).str.extract(r"(?:구|군)\s(\S+)\s+\d")[0]
target["road_class"] = np.select([road.str.endswith("대로", na=False), road.str.endswith("길", na=False), road.str.endswith("로", na=False)],
                                 ["대로", "길", "로"], default="미상")

# 프랜차이즈 추정: 지점명 제거한 상호가 개업 이전에 서울에 5곳 이상
def brand(s):
    import re
    s = re.sub(r"[\(\[].*?[\)\]]", " ", str(s)).strip()
    tok = s.split()[0] if s.split() else ""
    tok = tok.lower()
    STOP = {"주식회사", "(주)", "유한회사", "농업회사법인", "이자카야", "cafe", "coffee", "카페", "커피", "the", "포장마차", "레스토랑", "치킨", "호프"}
    return tok if len(tok) >= 3 and tok not in STOP else ""
U["brand"] = U["사업장명"].map(brand)
U = U.sort_values("open")
U["brand_prior"] = U.groupby("brand").cumcount()
first = U.groupby("brand")["open"].apply(lambda x: np.sort(x.values)).to_dict()
target["brand"] = target["사업장명"].map(brand)
target["brand_prior"] = [np.searchsorted(first.get(b, np.array([], dtype="datetime64[ns]")), o) for b, o in zip(target["brand"], to)]
target["franchise"] = ((target["brand_prior"] >= 5) & (target["brand"] != "")).astype(int)
print(f"지점 특성 생성 {__import__('time').time()-t0:.0f}초 | 프랜차이즈 추정 {target.franchise.mean():.1%} | 도로: {target.road_class.value_counts(normalize=True).round(3).to_dict()}")


# ---------- 6. 서울시 리포트 지표 vs 이 서비스 특성 ----------
d = target
d["has_prior"] = (d["prior_closures"] > 0).astype(int)
d["prior_mean_days"] = d["prior_mean_days"].fillna(-1)
d["log_area"] = np.log1p(d["area"]); d["month"] = d["open"].dt.month
for c in ["총_유동인구_수", "총_상주인구_수", "총_직장_인구_수", "당월_매출_금액", "sales_per_store", "전체_점포_수"]:
    d["log_" + c] = np.log1p(d[c])
CAT_BASE, NUM_BASE = ["업종", "gu"], ["log_area", "month", "floor"]
NUM_SPOT = ["prior_closures", "prior_mean_days", "has_prior"]
CAT_DONG = ["상권_변화_지표_명"]
NUM_DONG = ["log_총_유동인구_수", "log_총_상주인구_수", "log_총_직장_인구_수", "운영_영업_개월_평균", "폐업_영업_개월_평균",
            "log_전체_점포_수", "franchise_ratio", "개업_율", "폐업_률", "log_당월_매출_금액", "log_sales_per_store"]
CAT_PT = ["road_class"]
NUM_PT = ["comp_same_300", "comp_all_300", "closed_same_300_1y", "comp_ratio", "bldg_active", "franchise"]

def pipe(cat, num, model):
    ct = ColumnTransformer([
        ("c", make_pipeline(SimpleImputer(strategy="constant", fill_value="없음"), OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat),
        ("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), num)])
    return make_pipeline(ct, model)

d["y"] = (d["closed"] & (d["days"] <= 730)).astype(int)
tr, te = d[d["open"] < "2024-01-01"], d[d["open"] >= "2024-01-01"]
print(f"학습 {len(tr):,} / 테스트 {len(te):,} | 폐업률 {tr.y.mean():.1%} / {te.y.mean():.1%}")
print(f"테스트 상권 지표 결측: 점포 {te['전체_점포_수'].isna().mean():.1%}, 유동인구 {te['총_유동인구_수'].isna().mean():.1%}")
SETS = {
    "A 업종만 (서울 평균)": (["업종"], []),
    "B 서울시 리포트 지표 (업종+자치구+행정동 상권 지표)": (["업종", "gu"] + CAT_DONG, NUM_DONG),
    "C 이 서비스 (가게+같은 자리+지점)": (CAT_BASE + CAT_PT, NUM_BASE + NUM_SPOT + NUM_PT),
    "D 이 서비스 + 서울시 지표": (CAT_BASE + CAT_PT + CAT_DONG, NUM_BASE + NUM_SPOT + NUM_PT + NUM_DONG),
}
rng = np.random.default_rng(0); yv = te.y.values
Bs = [rng.integers(0, len(te), len(te)) for _ in range(500)]
probs, grades = {}, {}
for name, (cat, num) in SETS.items():
    p = pipe(cat, num, LogisticRegression(max_iter=3000)).fit(tr[cat+num], tr.y)
    pt, pr = p.predict_proba(te[cat+num])[:,1], p.predict_proba(tr[cat+num])[:,1]
    probs[name] = pt
    a = [roc_auc_score(yv[b], pt[b]) for b in Bs]
    q1, q2 = np.quantile(pr, [1/3, 2/3])
    g = np.digitize(pt, [q1, q2]); grades[name] = g
    rates = [yv[g==k].mean() if (g==k).any() else float("nan") for k in range(3)]
    share = [(g==k).mean() for k in range(3)]
    print(f"{name}\n   AUC {roc_auc_score(yv, pt):.3f} [95% {np.quantile(a,.025):.3f}~{np.quantile(a,.975):.3f}] | 등급 폐업률 낮/보/높 {[round(r*100,1) for r in rates]} 비중 {[round(s,2) for s in share]} | 높음/평균 {rates[2]/yv.mean():.2f}배")
def dci(k1, k2):
    p1, p2 = probs[k1], probs[k2]
    dd = [roc_auc_score(yv[b], p1[b]) - roc_auc_score(yv[b], p2[b]) for b in Bs]
    print(f"ΔAUC [{k1[:1]}] - [{k2[:1]}]: {roc_auc_score(yv,p1)-roc_auc_score(yv,p2):+.3f} [95% {np.quantile(dd,.025):+.3f}~{np.quantile(dd,.975):+.3f}]")
ks = list(SETS)
dci(ks[1], ks[0]); dci(ks[2], ks[1]); dci(ks[3], ks[2])

# 서울시 지표로 "같은 등급(높음)"을 받은 업소 안에서도 이 서비스가 다시 갈라내는지
gB, gC = grades[ks[1]], grades[ks[2]]
print("\n서울시 지표 등급별로, 이 서비스 등급에 따른 실제 2년 내 폐업률 (%, n)")
for kb, nb_ in enumerate(["낮음", "보통", "높음"]):
    row = []
    for kc in range(3):
        m = (gB == kb) & (gC == kc)
        row.append(f"{yv[m].mean()*100:.1f} (n={m.sum():,})" if m.sum() else "-")
    print(f"  서울시 {nb_}: 이 서비스 낮음/보통/높음 = {row}")
