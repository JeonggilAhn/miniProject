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

# ---------- 6. 학습 ----------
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
SETS = {"기본": (CAT_BASE, NUM_BASE),
        "+같은 자리 +상권 (이전 최고)": (CAT_BASE + CAT_DONG, NUM_BASE + NUM_SPOT + NUM_DONG),
        "+지점 특성": (CAT_BASE + CAT_PT, NUM_BASE + NUM_PT),
        "전체 (+같은 자리 +상권 +지점)": (CAT_BASE + CAT_DONG + CAT_PT, NUM_BASE + NUM_SPOT + NUM_DONG + NUM_PT)}

def pipe(cat, num, model):
    ct = ColumnTransformer([
        ("c", make_pipeline(SimpleImputer(strategy="constant", fill_value="없음"), OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat),
        ("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), num)])
    return make_pipeline(ct, model)



from lifelines import CoxPHFitter
from lifelines.utils import concordance_index
d["y"] = (d["closed"] & (d["days"] <= 730)).astype(int)
cat, num = CAT_BASE + CAT_PT, NUM_BASE + NUM_SPOT + NUM_PT
tr, te = d[d["open"] < "2024-01-01"].copy(), d[d["open"] >= "2024-01-01"].copy()
yv = te.y.values
# 분류 모델 (기준)
lr = pipe(cat, num, LogisticRegression(max_iter=3000)).fit(tr[cat+num], tr.y)
p_lr = lr.predict_proba(te[cat+num])[:, 1]
# 생존 모델: 학습 업소는 2025-12-31까지 관측한 것으로 절단 (분류 라벨과 같은 정보량)
TR_END = pd.Timestamp("2025-12-31")
end_obs = np.minimum(tr["end"].values.astype("datetime64[ns]"), np.datetime64(TR_END))
tr["T"] = (pd.to_datetime(end_obs) - tr["open"]).dt.days.clip(lower=1)
tr["E"] = (tr["closed"] & (tr["close"] <= TR_END)).astype(int)
ct = lr.steps[0][1]
Xtr = pd.DataFrame(ct.transform(tr[cat+num]), index=tr.index); Xtr.columns = [f"f{i}" for i in range(Xtr.shape[1])]
Xte = pd.DataFrame(ct.transform(te[cat+num]), index=te.index); Xte.columns = Xtr.columns
keep = Xtr.columns[Xtr.std() > 0]
cph = CoxPHFitter(penalizer=0.01).fit(pd.concat([Xtr[keep], tr[["T","E"]]], axis=1), "T", "E")
s2 = cph.predict_survival_function(Xte[keep], times=[365, 730]).T
p_cox = 1 - s2[730].values
print(f"학습 {len(tr):,} (관측 중 폐업 {tr.E.mean():.1%}, 나머지는 중도절단) / 테스트 {len(te):,}")
for name, p in [("로지스틱 (2년 폐업 분류)", p_lr), ("Cox 생존 모델 (2년 폐업 확률)", p_cox)]:
    pr = (lr.predict_proba(tr[cat+num])[:,1] if name.startswith("로지") else 1 - cph.predict_survival_function(Xtr[keep], times=[730]).T[730].values)
    q = np.quantile(pr, [1/3, 2/3]); g = np.digitize(p, q); r = [yv[g==k].mean() for k in range(3)]
    print(f"  {name:<28} AUC {roc_auc_score(yv, p):.3f} | 등급 {[round(x,3) for x in r]} 높음/평균 {r[2]/yv.mean():.2f}배 | 평균 예측 {p.mean():.1%} vs 실제 {yv.mean():.1%}")
# C-index: 테스트 업소 전체 관측 기간 (2026-12-16까지)
print(f"  C-index (테스트, 전체 관측) 로지스틱 {concordance_index(te.days, -p_lr, te.closed):.3f} / Cox {concordance_index(te.days, -p_cox, te.closed):.3f}")
# 예시: 상계동 페르소나와 비슷한 조건의 생존 곡선
ex = te[(te["업종"]=="호프치킨") & (te["area"].between(25, 35)) & (te["floor"]==1)]
if len(ex):
    sf = cph.predict_survival_function(Xte.loc[ex.index[:200], keep], times=[365, 730, 1095]).mean(axis=1)
    print(f"  예시: 호프·치킨 1층 25~35㎡ ({len(ex)}곳) 예측 생존율 1년 {sf[365]:.1%}, 2년 {sf[730]:.1%}, 3년 {sf[1095]:.1%}")
